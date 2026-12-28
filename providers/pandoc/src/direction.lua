-- Lay out Urdu, Arabic, Hebrew and other text from right to left. Markdown cannot say so, and Pandoc then goes from left to right.

if not pandoc.List {"docx", "odt", "html", "html5", "epub", "epub3"}:includes(FORMAT) then return {} end

local function rtl_letter(c)
  if c >= 0x660 and c <= 0x669 or c >= 0x6F0 and c <= 0x6F9 then return false end      -- digits fit both directions
  return c >= 0x590 and c <= 0x8FF or c >= 0xFB1D and c <= 0xFDFF or c >= 0xFE70 and c <= 0xFEFC
    or c >= 0x10800 and c <= 0x10FFF or c >= 0x1E800 and c <= 0x1EFFF
end

local function ltr_letter(c)
  return c >= 0x41 and c <= 0x5A or c >= 0x61 and c <= 0x7A or c >= 0xC0 and c < 0x590 or c >= 0x900 and c < 0x2000
    or c >= 0x2C00 and c < 0xD800 or c >= 0x20000 and c < 0x40000
end

local function direction(block)
  -- by the first letter, as in a browser, or by most letters: a sentence can start with a foreign name
  local text = pandoc.utils.stringify(block:walk {Code = function() return {} end, Math = function() return {} end,
                                                  CodeBlock = function() return {} end, RawInline = function() return {} end})
  local first, balance = nil, 0
  for _, c in utf8.codes(text, true) do
    local way = rtl_letter(c) and "rtl" or ltr_letter(c) and "ltr"
    if way then
      first = first or way
      balance = balance + (way == "rtl" and 1 or -1)
    end
  end
  return first and (first == "rtl" or balance > 0) and "rtl" or first and "ltr"
end

local code_in_text = {CodeBlock = function(code) return pandoc.Div({code}, {dir = "ltr"}) end}

local function lone_tag(block)
  -- the name of an HTML tag that is written on its own and cannot hold a group, and whether it closes
  if block.t ~= "RawBlock" or not block.format:match("^html") then return end
  local slash, name = block.text:match("^%s*<(/?)(%a%w*)[^<>]*>%s*$")
  if name and pandoc.List {"p", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr", "ul", "ol", "dl"}:includes(name:lower()) then
    return name:lower(), slash == "/"
  end
end

function Pandoc(doc)
  local out, group, inside = pandoc.Blocks {}, nil, nil
  for _, block in ipairs(doc.blocks) do
    local name, closes = lone_tag(block)
    if name and not closes then
      inside = inside or name
    elseif name == inside then
      inside = nil
    end
    local way = not inside and block.t ~= "CodeBlock" and block.t ~= "RawBlock" and direction(block)
    if block.attributes and block.attributes.dir then way = "ltr" end     -- the author knows better
    if way == nil and group and not inside then way = "rtl" end       -- a picture or a number between such text
    if way == "rtl" and block.t == "Header" and FORMAT ~= "docx" and FORMAT ~= "odt" then
      block.attributes.dir = "rtl"      -- a book is split at its headings, which only works outside of a group
      group = nil
      out:insert(block)
    elseif way == "rtl" then
      if not group then
        group = pandoc.Div({}, {dir = "rtl"})
        out:insert(group)
        group = out[#out]
      end
      group.content:insert(block:walk(code_in_text))
    else
      group = nil
      out:insert(block)
    end
  end
  doc.blocks = out
  return doc
end
