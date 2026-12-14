import { marked } from "./marked.js";
import DOMPurify from "./purify.js";

export function markdown(text) {
  return DOMPurify.sanitize(marked.parse(String(text ?? ""), { breaks: true }), {
    ALLOWED_TAGS: [
      "p", "br", "h1", "h2", "h3", "h4", "h5", "h6", "hr",
      "strong", "em", "del", "blockquote", "ul", "ol", "li",
      "pre", "code", "a", "table", "thead", "tbody", "tr", "th", "td",
    ],
    ALLOWED_ATTR: ["href", "title", "start", "align"],
    ALLOW_DATA_ATTR: false,
    ALLOW_ARIA_ATTR: false,
  });
}
