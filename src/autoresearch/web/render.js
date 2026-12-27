// Turns log events into readable HTML: Markdown and LaTeX for prose, a terminal for commands.

const cdn = "https://cdn.jsdelivr.net/npm/";
const libraries = await Promise.all([
  import(cdn + "marked@15.0.12/+esm"), import(cdn + "marked-katex-extension@5.1.4/+esm"), import(cdn + "dompurify@3.2.6/+esm"),
]).catch(() => null); // offline: show plain text

let toHtml = null;
if (libraries) {
  const [{ Marked }, { default: katex }, { default: purify }] = libraries;
  const marked = new Marked({ breaks: true, gfm: true }, katex({ throwOnError: false, nonStandard: true, output: "html" }));
  // Agents are untrusted: no scripts, forms or remote images. KaTeX draws roots with svg and path.
  const rules = { FORBID_TAGS: ["img", "form", "input", "button", "iframe", "video", "audio", "style", "image", "feimage", "use", "foreignobject"] };
  toHtml = text => purify.sanitize(marked.parse(text
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, math) => `\n$$\n${math.trim()}\n$$\n`).replace(/\\\((.+?)\\\)/g, "$$$1$$")), rules);
}

export const element = (tag, className = "", text = "") => Object.assign(document.createElement(tag), { className, textContent: text });

export function prose(text) {
  const box = element("div", "prose", text);
  if (toHtml) {
    box.innerHTML = toHtml(text);
    box.querySelectorAll("a").forEach(a => { a.setAttribute("target", "_blank"); a.setAttribute("rel", "noreferrer"); });
  } else box.classList.add("plain");
  return box;
}

export const withoutCd = command => command.replace(/^cd ("[^"]*"|\S+) *(&&|;|\n) */, "");

/** The body of one log entry, or null if there is nothing to show. */
export function entry(event) {
  switch (event.type) {
    case "message": return prose(event.text);
    case "note": return Object.assign(prose(event.text), { className: "prose note" });
    case "tool": {
      const { tool, text } = event;
      if (tool === "Bash") return element("pre", "command", withoutCd(text));
      const line = element("p", "tool", tool + " ");
      line.append(element("code", "", text));
      return line;
    }
    case "output": return event.text ? folded("output", event.text) : null;
    case "check": {
      const box = element("div", `check ${event.ok ? "pass" : "fail"}`);
      box.append(element("b", "", event.ok ? "Automatic check passed" : "Automatic check failed"), folded("output", event.text));
      return box;
    }
    case "stop": return element("p", "stopped", "Stopped by the master");
    default: return null;
  }
}

/** Long output starts folded. */
function folded(className, text) {
  const lines = text.trimEnd().split("\n"), pre = element("pre", className, text.trimEnd());
  if (lines.length <= 6) return pre;
  const box = element("details");
  box.append(element("summary", "", `${lines.length} lines of output`), pre);
  return box;
}
