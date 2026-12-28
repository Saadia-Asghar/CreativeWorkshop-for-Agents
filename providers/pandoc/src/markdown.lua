-- Markdown as people write it for GitHub: HTML tags between the text, and formulas in backticks.
-- Pandoc passes HTML tags through untouched, and a format that is not HTML then loses them:
-- pictures disappear, a line break glues two words together, a table becomes loose lines.
-- Here Pandoc's own HTML reader reads the tags, with a mark in place of the Markdown between them.

local KEEPS_HTML = {html = true, html5 = true, epub = true, epub3 = true, gfm = true, rst = true}

local MARK = "cwkept"      -- letters only, because it is also used as a pattern

-- Tags whose meaning is lost without their pair. Others, such as <div>, only group blocks that are kept anyway.
local INLINE = pandoc.List {"a", "abbr", "b", "big", "cite", "code", "del", "dfn", "em", "i", "ins", "kbd", "mark", "q",
                            "s", "samp", "small", "span", "strike", "strong", "sub", "sup", "tt", "u", "var"}
local BLOCK = pandoc.List {"table", "ul", "ol", "dl", "blockquote", "figure", "h1", "h2", "h3", "h4", "h5", "h6"}
local VOID = pandoc.List {"br", "hr", "img", "wbr"}

local function whole_pre(open, content)
  -- The reader takes <pre> for code only with <code> in it, and makes a paragraph of anything else.
  if content:find("<[cC][oO][dD][eE]") or content:find("<[iI][mM][gG]") or content:find("<[aA]%s") then return end
  content = content:gsub("<[bB][rR]%s*/?>", "\n"):gsub("</?%a[^<>]*>", ""):gsub("^\r?\n", "")
  return open .. "<code>" .. content .. "</code></pre>"
end

local function read(text)
  -- An embedded page has no place in these formats, and the reader would go and fetch it.
  local found
  repeat text, found = text:gsub("</?[iI][fF][rR][aA][mM][eE][^>]*>", "") until found == 0
  text = text:gsub("(<[pP][rR][eE]%f[%s>][^<>]*>)(.-)</[pP][rR][eE]>", whole_pre)
  -- {}: no access to files or the web. Nothing comes back for HTML that is too broken to read.
  local fine, doc = pcall(pandoc.read, text, "html-auto_identifiers", nil, {})
  return fine and doc.blocks or pandoc.Blocks {}
end

local function tag_of(element)
  -- the name of a lone tag, and whether it opens or closes
  if element.t ~= "RawInline" and element.t ~= "RawBlock" or not element.format:match("^html") then return end
  local slash, name, rest = element.text:match("^%s*<(/?)(%a%w*)(.-)>%s*$")
  if not name or rest:gsub('"[^"]*"', ""):gsub("'[^']*'", ""):find("[<>]") then return end     -- a tag with its content
  return name:lower(), slash == "/" and "close" or rest:match("/$") and "empty" or "open"
end

local function pair_up(list)
  -- the name of every lone tag, and for an opening tag the place of the one that closes it
  local names, ends, waiting = {}, {}, {}
  for i, element in ipairs(list) do
    local name, kind = tag_of(element)
    names[i] = name
    if kind == "open" then
      waiting[name] = {place = i, before = waiting[name]}
    elseif kind == "close" and waiting[name] then
      ends[waiting[name].place] = i
      waiting[name] = waiting[name].before
    end
  end
  return names, ends
end

local function put_back(blocks, kept)
  -- nil when the reader had no place for a part, so that the caller can leave everything as it was
  local used = {}
  local function original(element)
    local number = tonumber((element.identifier:match("^" .. MARK .. "(%d+)$")))
    if number and kept[number] then
      used[number] = true
      return kept[number]
    end
  end
  blocks = blocks:walk {Span = original, Div = original}
  for i = 1, #kept do
    if not used[i] then return end
  end
  return blocks
end

local RICH = {Link = true, Image = true, Note = true, Math = true}

local function as_code(list)
  -- code is plain text, so anything that is more than text has to stay beside it
  local rich = false
  local function look(element) if RICH[element.t] then rich = true end end
  list = pandoc.Inlines(list):walk {
    -- outside of code, a word after a backslash is LaTeX
    RawInline = function(raw) if raw.format:match("tex$") then return pandoc.Str(raw.text) end end,
  }
  list:walk {Inline = look}
  if not rich then return {pandoc.Code(pandoc.utils.stringify(list))} end
  return list:walk {
    traverse = "topdown",
    Note = function(note) return note, false end,
    Str = function(str) return pandoc.Code(str.text) end,
  }
end

local function inlines(list)
  local names, ends = pair_up(list)
  if not next(names) then return end

  local function convert(first, final)
    local out, i = pandoc.List {}, first
    while i <= final do
      local name, last = names[i], ends[i]
      if name == "br" then
        out:insert(pandoc.LineBreak())
      elseif name and VOID:includes(name) then
        out:extend(pandoc.utils.blocks_to_inlines(read(list[i].text)))
      elseif last and last <= final and INLINE:includes(name) then
        local inner = convert(i + 1, last - 1)
        if name == "code" or name == "tt" or name == "samp" then
          out:extend(as_code(inner))
        else
          local found = put_back(read(list[i].text .. '<span id="' .. MARK .. '1"></span>' .. list[last].text), {inner})
          out:extend(found and pandoc.utils.blocks_to_inlines(found) or inner)
        end
        i = last
      else
        out:insert(list[i])
      end
      i = i + 1
    end
    return out
  end

  return convert(1, #list)
end

local function is_html(block)
  return block.t == "RawBlock" and block.format:match("^html")
end

local function region(list, first, last, heading)
  -- the blocks that a pair of tags and everything between them stand for, or nil
  local text, kept = {}, {}
  for i = first, last do
    local block = list[i]
    if is_html(block) then
      -- a heading has no room for paragraphs, only for what is in them
      if not (heading and tag_of(block) == "p") then text[#text + 1] = block.text end
    else
      local inline = block.t == "Plain" or heading and block.t == "Para"
      if heading and not inline then return end      -- a list, say, cannot be part of a heading
      kept[#kept + 1] = inline and block.content or pandoc.Blocks {block}
      local shape = inline and "span" or "div"
      text[#text + 1] = ('<%s id="%s%d"></%s>'):format(shape, MARK, #kept, shape)
    end
  end
  return put_back(read(table.concat(text, "\n")), kept)
end

local function blocks(list)
  local names, ends = pair_up(list)
  local out, i = pandoc.List {}, 1
  while i <= #list do
    local name, last = names[i], ends[i]
    local found = last and BLOCK:includes(name) and region(list, i, last, name:match("^h%d$"))
    if found then
      out:extend(found)
      i = last
    elseif is_html(list[i]) and (not name or VOID:includes(name)) then
      out:extend(read(list[i].text))      -- <hr>, or a tag with its content, such as <pre>
    else
      out:insert(list[i])
    end
    i = i + 1
  end
  return out
end

local function formula(math)
  local text = math.text:match("^`(.*)`$")
  if text then
    math.text = text
    return math
  end
end

local function formula_block(code)
  if code.classes[1] ~= "math" then return end
  local text = code.text:gsub("\n%s*\n", "\n"):match("^%s*(.-)%s*$")      -- LaTeX allows no empty line in a formula
  if text == "" then return end
  local math = pandoc.Math("DisplayMath", text)
  return pandoc.Para {code.identifier == "" and math or pandoc.Span({math}, {id = code.identifier})}
end

local PAGE_BREAK = pandoc.List {"\\newpage", "\\pagebreak", "\\clearpage"}

local function page_break(para)
  -- a command for the printer on a line of its own is not text
  local only = para.content[1]
  if #para.content == 1 and only.t == "Str" and PAGE_BREAK:includes(only.text) then return {} end
end

local filters = {{Math = formula, CodeBlock = formula_block, Para = page_break}}
if not KEEPS_HTML[FORMAT] then
  filters[2] = {Inlines = inlines, Blocks = blocks}
end
return filters
