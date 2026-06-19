// Compact, safe Markdown renderer for agent content.
// Content originates from our own agents; we escape all HTML first, then apply
// a limited, known set of Markdown transforms — so dangerouslySetInnerHTML is safe.

import { SourceMap } from "@/lib/types";

function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function attr(s: string): string {
  return escapeHtml(s).replace(/"/g, "&quot;");
}

function renderInline(text: string, sources?: SourceMap): string {
  let t = escapeHtml(text);
  t = t.replace(
    /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
    '<a href="$2" target="_blank" rel="noopener" class="text-sky-300 underline decoration-sky-300/40 hover:decoration-sky-300">$1</a>',
  );
  // Citation markers [1], [2] -> badges, linked to the source when known.
  t = t.replace(/\[(\d{1,3})\]/g, (_m, num: string) => {
    const ref = sources?.[parseInt(num, 10)];
    if (ref?.url) {
      return `<a href="${attr(ref.url)}" target="_blank" rel="noopener" title="${attr(ref.title)}" class="citation citation-link">${num}</a>`;
    }
    return `<sup class="citation">${num}</sup>`;
  });
  t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  t = t.replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");
  t = t.replace(/`([^`]+)`/g, '<code class="md-code">$1</code>');
  t = t.replace(
    /(^|\s)(https?:\/\/[^\s<]+)/g,
    '$1<a href="$2" target="_blank" rel="noopener" class="text-sky-300 underline decoration-sky-300/40 hover:decoration-sky-300 break-all">$2</a>',
  );
  return t;
}

function toHtml(text: string, sources?: SourceMap): string {
  const lines = text.split("\n");
  let html = "";
  let inList = false;
  const closeList = () => {
    if (inList) {
      html += "</ul>";
      inList = false;
    }
  };
  for (const raw of lines) {
    const line = raw.trimEnd();
    const h = line.match(/^(#{1,3})\s+(.*)$/);
    const li = line.match(/^[-*]\s+(.*)$/);
    if (h) {
      closeList();
      const lvl = h[1].length;
      const cls =
        lvl === 1
          ? "text-lg font-semibold mt-3 mb-1"
          : lvl === 2
            ? "text-base font-semibold mt-3 mb-1"
            : "text-sm font-semibold mt-2 mb-1";
      html += `<h${lvl} class="${cls}">${renderInline(h[2], sources)}</h${lvl}>`;
    } else if (li) {
      if (!inList) {
        html += '<ul class="list-disc pl-5 my-1.5 space-y-1">';
        inList = true;
      }
      html += `<li>${renderInline(li[1], sources)}</li>`;
    } else if (line === "") {
      closeList();
    } else {
      closeList();
      html += `<p class="my-1.5 leading-relaxed">${renderInline(line, sources)}</p>`;
    }
  }
  closeList();
  return html;
}

export default function Markdown({
  text,
  sources,
  className = "",
}: {
  text: string;
  sources?: SourceMap;
  className?: string;
}) {
  return (
    <div
      className={`md-body text-sm text-zinc-200/90 ${className}`}
      dangerouslySetInnerHTML={{ __html: toHtml(text, sources) }}
    />
  );
}
