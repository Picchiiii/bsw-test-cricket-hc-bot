// Shared building blocks for the two BSW guides (docx-js).
const fs = require("fs");
const d = require("docx");
const {
  Document, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle, AlignmentType,
  HeadingLevel, LevelFormat, PageBreak, Header, Footer, PageNumber, TableOfContents, ImageRun, Packer, TabStopType,
} = d;

const C = { board: "16402B", deep: "0F2E1F", gold: "E2A93B", red: "A8322D", muted: "5D6A60", line: "C9D0C5", paper: "F4F6EF", code: "EEF1EA", tip: "FBF3E0" };
const FONT = "Arial";
const MONO = "Consolas";
const PAGE_W = 11906, MARGIN = 1134, CONTENT = PAGE_W - 2 * MARGIN; // A4, 2 cm margins

// inline markup: **bold**, `code`, _italic_
function runs(text, base = {}) {
  const out = [];
  // emojis would make Word embed the whole Segoe UI Emoji font (4 MB) in the PDF, so they are dropped
  text = String(text).replace(/\p{Extended_Pictographic}\uFE0F?\s?/gu, "");
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/);
  for (const p of parts) {
    if (!p) continue;
    if (p.startsWith("**") && p.endsWith("**")) out.push(new TextRun({ ...base, text: p.slice(2, -2), bold: true }));
    else if (p.startsWith("`") && p.endsWith("`") && p.length > 1)
      out.push(new TextRun({ ...base, text: p.slice(1, -1), font: MONO, size: (base.size || 21) - 1, color: base.color || C.deep, shading: { type: ShadingType.CLEAR, fill: C.code, color: "auto" } }));
    else out.push(new TextRun({ ...base, text: p }));
  }
  return out;
}

class Doc {
  constructor(title, subtitle) {
    this.title = title;
    this.subtitle = subtitle;
    this.body = [];
    this.lists = 0;
    this.numConfigs = [];
  }
  add(...x) { this.body.push(...x); return this; }
  h1(t, { newPage = true } = {}) {
    return this.add(new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: newPage, children: [new TextRun(t)] }));
  }
  h2(t) { return this.add(new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] })); }
  h3(t) { return this.add(new Paragraph({ heading: HeadingLevel.HEADING_3, children: runs(t) })); }
  p(t, opts = {}) { return this.add(new Paragraph({ spacing: { after: 120 }, ...opts, children: runs(t, opts.run || {}) })); }
  lede(t) { return this.p(t, { run: { color: C.muted, size: 23 }, spacing: { after: 200 } }); }
  label(label, text) {
    return this.add(new Paragraph({ spacing: { after: 60 }, indent: { left: 240 }, children: [new TextRun({ text: `${label}: `, bold: true, color: C.board }), ...runs(text)] }));
  }
  bullets(items, level = 0) {
    for (const it of items) {
      if (Array.isArray(it)) { this.bullets(it, level + 1); continue; }
      this.body.push(new Paragraph({ numbering: { reference: "bullets", level }, spacing: { after: 60 }, children: runs(it) }));
    }
    return this;
  }
  steps(items) {
    const ref = `num${++this.lists}`;
    this.numConfigs.push({
      reference: ref,
      levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 500, hanging: 360 } }, run: { bold: true, color: C.board } } }],
    });
    for (const it of items) this.body.push(new Paragraph({ numbering: { reference: ref, level: 0 }, spacing: { after: 80 }, children: runs(it) }));
    return this;
  }
  code(text) {
    const lines = String(text).replace(/\n$/, "").split("\n");
    lines.forEach((line, i) =>
      this.body.push(new Paragraph({
        shading: { type: ShadingType.CLEAR, fill: C.code, color: "auto" },
        border: { left: { style: BorderStyle.SINGLE, size: 18, color: C.board, space: 6 } },
        spacing: { before: i === 0 ? 80 : 0, after: i === lines.length - 1 ? 160 : 0, line: 252 },
        indent: { left: 120 },
        children: [new TextRun({ text: line.length ? line : " ", font: MONO, size: 17, color: C.deep })],
      }))
    );
    return this;
  }
  callout(title, text, kind = "tip") {
    const fill = kind === "warn" ? "FBE9E7" : C.tip;
    const bar = kind === "warn" ? C.red : C.gold;
    const paras = Array.isArray(text) ? text : [text];
    const base = { shading: { type: ShadingType.CLEAR, fill, color: "auto" }, border: { left: { style: BorderStyle.SINGLE, size: 24, color: bar, space: 8 } }, indent: { left: 160, right: 160 } };
    this.body.push(new Paragraph({ ...base, spacing: { before: 120, after: 0 }, keepNext: true, children: [new TextRun({ text: title, bold: true, color: C.deep })] }));
    paras.forEach((t, i) => this.body.push(new Paragraph({ ...base, spacing: { after: i === paras.length - 1 ? 180 : 0 }, children: runs(t) })));
    return this;
  }
  table(headers, rows, widths, { mono = [], size = 19 } = {}) {
    const total = widths.reduce((a, b) => a + b, 0);
    const scale = CONTENT / total;
    const w = widths.map((x) => Math.floor(x * scale));
    w[w.length - 1] += CONTENT - w.reduce((a, b) => a + b, 0);
    const border = { style: BorderStyle.SINGLE, size: 4, color: C.line };
    const borders = { top: border, bottom: border, left: border, right: border };
    const cell = (text, i, head, shade) =>
      new TableCell({
        width: { size: w[i], type: WidthType.DXA },
        borders,
        shading: { type: ShadingType.CLEAR, fill: head ? C.board : shade ? C.paper : "FFFFFF", color: "auto" },
        margins: { top: 60, bottom: 60, left: 100, right: 100 },
        children: String(text).split("\n").map((line) =>
          new Paragraph({
            spacing: { after: 0 },
            children: head
              ? [new TextRun({ text: line, bold: true, color: "FFFFFF", size })]
              : mono.includes(i) ? runs("`" + line.replace(/`/g, "") + "`", { size }) : runs(line, { size }),
          })
        ),
      });
    return this.add(
      new Table({
        width: { size: CONTENT, type: WidthType.DXA },
        columnWidths: w,
        rows: [
          new TableRow({ tableHeader: true, cantSplit: true, children: headers.map((h, i) => cell(h, i, true)) }),
          ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false, ri % 2 === 1)) })),
        ],
      }),
      new Paragraph({ spacing: { after: 120 }, children: [] })
    );
  }

  cover({ logo, kicker, version, date, audience }) {
    const kids = [];
    kids.push(new Paragraph({ spacing: { before: 1400, after: 300 }, alignment: AlignmentType.LEFT, children: [new ImageRun({ type: "jpg", data: fs.readFileSync(logo), transformation: { width: 120, height: 120 } })] }));
    kids.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: kicker.toUpperCase(), bold: true, color: C.gold, size: 22, characterSpacing: 40 })] }));
    kids.push(new Paragraph({ spacing: { after: 200 }, children: [new TextRun({ text: this.title, bold: true, size: 64, color: C.deep, font: FONT })] }));
    kids.push(new Paragraph({ spacing: { after: 500 }, border: { bottom: { style: BorderStyle.SINGLE, size: 18, color: C.gold, space: 12 } }, children: [new TextRun({ text: this.subtitle, size: 28, color: C.muted })] }));
    kids.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: "Bot version  ", bold: true, color: C.board }), new TextRun(version)] }));
    kids.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: "Written  ", bold: true, color: C.board }), new TextRun(date)] }));
    kids.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: "For  ", bold: true, color: C.board }), new TextRun(audience)] }));
    this.body.unshift(...kids);
    return this;
  }
  contents() {
    this.body.push(new Paragraph({ pageBreakBefore: true, spacing: { after: 200 }, children: [new TextRun({ text: "Contents", bold: true, size: 36, color: C.deep })] }));
    this.body.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }));
    return this;
  }

  async save(path) {
    const doc = new Document({
      creator: "BSW Test Cricket",
      title: this.title,
      description: this.subtitle,
      features: { updateFields: true },
      styles: {
        default: { document: { run: { font: FONT, size: 21, color: "1F2620" }, paragraph: { spacing: { line: 288 } } } },
        paragraphStyles: [
          { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
            run: { font: FONT, size: 36, bold: true, color: C.deep },
            paragraph: { spacing: { before: 120, after: 200 }, keepNext: true, outlineLevel: 0, border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: C.gold, space: 6 } } } },
          { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
            run: { font: FONT, size: 27, bold: true, color: C.board },
            paragraph: { spacing: { before: 300, after: 120 }, keepNext: true, outlineLevel: 1 } },
          { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
            run: { font: FONT, size: 23, bold: true, color: C.deep },
            paragraph: { spacing: { before: 220, after: 80 }, keepNext: true, outlineLevel: 2 } },
        ],
      },
      numbering: {
        config: [
          { reference: "bullets", levels: [
            { level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 500, hanging: 280 } }, run: { color: C.board } } },
            { level: 1, format: LevelFormat.BULLET, text: "–", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 900, hanging: 280 } } } },
          ] },
          ...this.numConfigs,
        ],
      },
      sections: [{
        properties: { page: { size: { width: PAGE_W, height: 16838 }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN, header: 560, footer: 560 } }, titlePage: true },
        headers: {
          default: new Header({ children: [new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: C.line, space: 4 } }, tabStops: [{ type: TabStopType.RIGHT, position: CONTENT }],
            children: [new TextRun({ text: "BSW Test Cricket", bold: true, color: C.board, size: 17 }), new TextRun({ text: `\t${this.title}`, color: C.muted, size: 17 })] })] }),
          first: new Header({ children: [new Paragraph({ children: [] })] }),
        },
        footers: {
          default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Page ", color: C.muted, size: 17 }), new TextRun({ children: [PageNumber.CURRENT], color: C.muted, size: 17 }), new TextRun({ text: " of ", color: C.muted, size: 17 }), new TextRun({ children: [PageNumber.TOTAL_PAGES], color: C.muted, size: 17 })] })] }),
          first: new Footer({ children: [new Paragraph({ children: [] })] }),
        },
        children: this.body,
      }],
    });
    fs.writeFileSync(path, await Packer.toBuffer(doc));
  }
}

module.exports = { Doc, C, runs };
