/**
 * A small, safe Markdown renderer for assistant answers: headings, paragraphs,
 * bold, italic, inline code, code blocks, lists, tables and rules. It builds React elements
 * only (no HTML strings), so model text can never inject markup.
 */
import type { ReactNode } from "react";
import { inlinePieces } from "./markdown-inline";

/** The site a link leads to, unless its label already starts with it. */
export function linkSite(label: string, href: string): string | null {
  let site: string;
  try { site = new URL(href).host; } catch { return href; }
  const plain = (text: string) => text.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "");
  return plain(label) === plain(site) || plain(label).startsWith(plain(site) + "/") ? null : site;
}

function inline(text: string, key: string): ReactNode[] {
  return inlinePieces(text).map((piece, index) => {
    const k = `${key}-${index}`;
    if (piece.kind === "text") return piece.text;
    if (piece.kind === "code") return <code key={k}>{piece.text}</code>;
    if (piece.kind === "link") {
      const site = linkSite(piece.text, piece.href);
      return <a key={k} href={piece.href} target="_blank" rel="noreferrer noopener">{piece.text}{site && <small> (<bdi>{site}</bdi>)</small>}</a>;
    }
    if (piece.kind === "strong") return <strong key={k}>{inline(piece.text, k)}</strong>;
    if (piece.kind === "strong-em") return <strong key={k}><em>{inline(piece.text, k)}</em></strong>;
    return <em key={k}>{inline(piece.text, k)}</em>;
  });
}

const cells = (line: string) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(cell => cell.trim().replace(/<br\s*\/?>/gi, " "));
const FENCE = /^(\s*)(`{3,}|~{3,})([^`]*)$/;

/** Invisible characters that change the direction of the text after them. */
const TURNING = /[\u202a-\u202e\u2066-\u2069]/g;

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(TURNING, "").replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i], key = `b${i}`;
    if (!line.trim()) { i++; continue; }
    const fence = FENCE.exec(line);
    if (fence) { // kept line by line, as written; without its end (an answer still arriving) it runs to the last line
      const [, indent, marks] = fence, code: string[] = [];
      for (i++; i < lines.length; i++) {
        const end = lines[i].trim();
        if (end.length >= marks.length && !end.replaceAll(marks[0], "")) { i++; break; }
        code.push(lines[i].startsWith(indent) ? lines[i].slice(indent.length) : lines[i].trimStart());
      }
      if (code.some(row => row.trim())) blocks.push(<pre key={key} tabIndex={0}><code>{code.join("\n")}</code></pre>);
      continue;
    }
    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    if (heading) { const level = Math.min(heading[1].length + 2, 6); const Tag = `h${level}` as "h3"; blocks.push(<Tag key={key}>{inline(heading[2], key)}</Tag>); i++; continue; }
    if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) { blocks.push(<hr key={key} />); i++; continue; }
    if (line.trim().startsWith("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      const head = cells(line); const rows: string[][] = []; i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) { rows.push(cells(lines[i])); i++; }
      blocks.push(<div key={key} className="md-table" tabIndex={0}><table><thead><tr>{head.map((c, j) => <th key={j} scope="col">{inline(c, `${key}h${j}`)}</th>)}</tr></thead>
        <tbody>{rows.map((row, r) => <tr key={r}>{head.map((_, j) => <td key={j}>{inline(row[j] ?? "", `${key}r${r}c${j}`)}</td>)}</tr>)}</tbody></table></div>);
      continue;
    }
    const bullet = /^\s*[-*+]\s+/, number = /^\s*\d+[.)]\s+/;
    if (bullet.test(line) || number.test(line)) {
      const ordered = number.test(line), marker = ordered ? number : bullet, items: string[] = [];
      while (i < lines.length && !FENCE.test(lines[i]) && (marker.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
        if (marker.test(lines[i])) items.push(lines[i].replace(marker, "")); else items[items.length - 1] += " " + lines[i].trim().replace(bullet, "");
        i++;
      }
      const List = ordered ? "ol" : "ul";
      blocks.push(<List key={key}>{items.map((item, j) => <li key={j}>{inline(item, `${key}i${j}`)}</li>)}</List>);
      continue;
    }
    const paragraph: string[] = [];
    while (i < lines.length && lines[i].trim() && !FENCE.test(lines[i]) && !/^(#{1,4})\s|^\s*[-*+]\s|^\s*\d+[.)]\s|^\s*\|/.test(lines[i])) { paragraph.push(lines[i].trim()); i++; }
    if (!paragraph.length) { paragraph.push(line.trim()); i++; }
    blocks.push(<p key={key}>{inline(paragraph.join(" "), key)}</p>);
  }
  return <div className="md">{blocks}</div>;
}
