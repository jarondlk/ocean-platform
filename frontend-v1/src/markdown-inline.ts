/** Splits one line of assistant Markdown into inline pieces: text, bold, italic, bold italic, code and web links. */
export type InlinePiece =
  | { kind: "text"; text: string }
  | { kind: "code"; text: string }
  | { kind: "link"; text: string; href: string }
  | { kind: "strong" | "em" | "strong-em"; text: string };

// An emphasis body may hold one level of the other marker (bold inside italic, italic inside bold),
// so "*the genus *Acanthopagrus* was found*" closes on the last star, not the inner one.
const NESTED_EM = String.raw`\*(?![\s*])[^*\n]*?[^\s*]\*`;
const NESTED_STRONG = String.raw`\*\*(?![\s*])[^*\n]*?[^\s*]\*\*`;
const PATTERN = new RegExp([
  String.raw`\*\*\*(?![\s*])[^*\n]*?[^\s*]\*\*\*`, // ***bold italic***
  String.raw`\*\*(?![\s*])(?:[^*\n]|${NESTED_EM})*?[^\s*]\*\*(?!\*)`, // **bold**, may hold *italic*
  "`[^`\n]+`",
  String.raw`\*(?![\s*])(?:[^*\n]|${NESTED_STRONG}|${NESTED_EM})*?[^\s*]\*(?!\*)`, // *italic*, may hold **bold** or *italic*
  String.raw`(?<![\p{L}\p{N}_])_(?![\s_])[^_\n]*?[^\s_]_(?![\p{L}\p{N}_])`, // _italic_, never inside snake_case words
  String.raw`\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)`,
].join("|"), "gu");

export function inlinePieces(text: string): InlinePiece[] {
  const out: InlinePiece[] = [];
  let last = 0;
  for (const match of text.matchAll(PATTERN)) {
    const token = match[0], at = match.index!;
    if (at > last) out.push({ kind: "text", text: text.slice(last, at) });
    if (token.startsWith("***")) out.push({ kind: "strong-em", text: token.slice(3, -3) });
    else if (token.startsWith("**")) out.push({ kind: "strong", text: token.slice(2, -2) });
    else if (token.startsWith("`")) out.push({ kind: "code", text: token.slice(1, -1) });
    else if (token.startsWith("[")) {
      const [, label, href] = /^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/.exec(token)!;
      out.push({ kind: "link", text: label, href });
    } else out.push({ kind: "em", text: token.slice(1, -1) });
    last = at + token.length;
  }
  if (last < text.length) out.push({ kind: "text", text: text.slice(last) });
  return out;
}
