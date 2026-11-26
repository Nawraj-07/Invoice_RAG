/** Lightweight markdown rendering without extra dependencies. */
export function formatAnswerHtml(text: string): string {
  const escaped = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  const withCodeBlocks = escaped.replace(
    /```([\s\S]*?)```/g,
    (_match, code: string) =>
      `<pre class="md-code"><code>${code.trim()}</code></pre>`,
  );

  const withInline = withCodeBlocks
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(
      /\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g,
      '<a href="$2" target="_blank" rel="noreferrer">$1</a>',
    );

  const lines = withInline.split(/\r?\n/);
  const html: string[] = [];
  let inList = false;
  let inOrdered = false;

  const closeLists = () => {
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
    if (inOrdered) {
      html.push("</ol>");
      inOrdered = false;
    }
  };

  for (const line of lines) {
    if (line.includes('class="md-code"')) {
      closeLists();
      html.push(line);
      continue;
    }

    const heading = line.match(/^\s*#{1,3}\s+(.+)$/);
    if (heading) {
      closeLists();
      html.push(`<h3 class="md-h">${heading[1]}</h3>`);
      continue;
    }

    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    const numbered = line.match(/^\s*\d+\.\s+(.+)$/);
    if (bullet) {
      if (inOrdered) {
        html.push("</ol>");
        inOrdered = false;
      }
      if (!inList) {
        html.push('<ul class="answer-list">');
        inList = true;
      }
      html.push(`<li>${bullet[1]}</li>`);
      continue;
    }
    if (numbered) {
      if (inList) {
        html.push("</ul>");
        inList = false;
      }
      if (!inOrdered) {
        html.push('<ol class="answer-list">');
        inOrdered = true;
      }
      html.push(`<li>${numbered[1]}</li>`);
      continue;
    }

    closeLists();
    if (!line.trim()) {
      html.push("<br />");
    } else {
      html.push(`<p>${line}</p>`);
    }
  }
  closeLists();
  return html.join("");
}
