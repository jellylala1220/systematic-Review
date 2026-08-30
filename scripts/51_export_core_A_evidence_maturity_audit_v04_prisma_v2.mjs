import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const root = path.resolve(import.meta.dirname, "..");
const extractedDir = path.join(root, "data", "extracted", "prisma_v2");
const tableDir = path.join(root, "outputs", "tables", "prisma_v2");
const previewDir = path.join(root, "outputs", "logs", "prisma_v2", "workbook_previews");
const detailCsv = path.join(extractedDir, "core_A_evidence_maturity_audit_v04_ai_assisted_pending_confirmation_prisma_v2.csv");
const summaryCsv = path.join(tableDir, "table3_evidence_maturity_matrix_v04_ai_assisted_pending_confirmation_prisma_v2.csv");
const outputPath = path.join(extractedDir, "core_A_evidence_maturity_audit_v04_ai_assisted_pending_confirmation_prisma_v2.xlsx");
const previewPath = path.join(previewDir, "core_A_evidence_maturity_audit_v04_preview.png");

function columnName(index) {
  let value = index + 1;
  let result = "";
  while (value) {
    const remainder = (value - 1) % 26;
    result = String.fromCharCode(65 + remainder) + result;
    value = Math.floor((value - 1) / 26);
  }
  return result;
}

function parseCSV(text) {
  const rows = [];
  let row = [];
  let value = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (char === '"' && quoted && text[i + 1] === '"') {
      value += '"';
      i += 1;
    } else if (char === '"') {
      quoted = !quoted;
    } else if (char === "," && !quoted) {
      row.push(value);
      value = "";
    } else if ((char === "\n" || char === "\r") && !quoted) {
      if (char === "\r" && text[i + 1] === "\n") i += 1;
      row.push(value);
      if (row.some((cell) => cell.length > 0)) rows.push(row);
      row = [];
      value = "";
    } else {
      value += char;
    }
  }
  if (value.length || row.length) {
    row.push(value);
    rows.push(row);
  }
  rows[0][0] = rows[0][0].replace(/^\uFEFF/, "");
  return rows;
}

const detailRows = parseCSV(await fs.readFile(detailCsv, "utf8"));
const summaryRows = parseCSV(await fs.readFile(summaryCsv, "utf8"));
const workbook = Workbook.create();

function addSheet(sheetName, rows, widths) {
  const sheet = workbook.worksheets.add(sheetName);
  const last = columnName(rows[0].length - 1);
  sheet.getRange(`A1:${last}${rows.length}`).values = rows;
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
  sheet.getRange(`A1:${last}1`).format = {
    fill: "#124A5A",
    font: { bold: true, color: "#FFFFFF" },
    wrapText: true,
    horizontalAlignment: "center",
    verticalAlignment: "center",
  };
  sheet.getRange(`A1:${last}1`).format.rowHeight = 44;
  sheet.getRange(`A2:${last}${rows.length}`).format = { wrapText: true, verticalAlignment: "top" };
  sheet.getRange(`A2:${last}${rows.length}`).format.rowHeight = sheetName === "Maturity_summary" ? 58 : 54;
  widths.forEach((width, index) => {
    sheet.getRange(`${columnName(index)}:${columnName(index)}`).format.columnWidth = width;
  });
  try {
    sheet.tables.add(`A1:${last}${rows.length}`, true, `${sheetName.replace(/[^A-Za-z]/g, "")}Table`);
  } catch {}
  return { sheet, last };
}

const summary = addSheet(
  "Maturity_summary",
  summaryRows,
  [34, 12, 16, 16, 16, 21, 25, 23, 54, 30],
);
const detail = addSheet(
  "Study_level_audit",
  detailRows,
  [17, 50, 10, 34, 25, 30, 30, 24, 30, 31, 70, 44, 48, 31, 24, 38],
);
detail.sheet.freezePanes.freezeRows(1);

const summaryInspection = await workbook.inspect({
  kind: "table",
  range: `Maturity_summary!A1:${summary.last}${summaryRows.length}`,
  include: "values,formulas",
  tableMaxRows: summaryRows.length,
  tableMaxCols: summaryRows[0].length,
  tableMaxCellChars: 100,
});
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 20 },
  summary: "Maturity workbook formula-error scan",
});
await fs.mkdir(previewDir, { recursive: true });
const preview = await workbook.render({
  sheetName: "Maturity_summary",
  range: `A1:${summary.last}${summaryRows.length}`,
  scale: 1,
  format: "png",
});
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);

console.log(`exported=${outputPath};summary_rows=${summaryRows.length - 1};detail_rows=${detailRows.length - 1}`);
console.log(summaryInspection.ndjson);
console.log(errors.ndjson);
