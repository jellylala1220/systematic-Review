import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const csvPath = path.join(root, "data", "extracted", "prisma_v2", "ai_assisted_core_A_extraction_batch04_model_evolution_prisma_v2.csv");
const outputPath = csvPath.replace(/\.csv$/, ".xlsx");
const previewPath = path.join(root, "outputs", "logs", "prisma_v2", "workbook_previews", "ai_assisted_core_A_extraction_batch04_model_evolution_prisma_v2_preview.png");

function columnName(index) {
  let value = index + 1;
  let output = "";
  while (value) {
    const remainder = (value - 1) % 26;
    output = String.fromCharCode(65 + remainder) + output;
    value = Math.floor((value - 1) / 26);
  }
  return output;
}
function countColumns(headerLine) {
  let count = 1;
  let quoted = false;
  for (let index = 0; index < headerLine.length; index += 1) {
    const char = headerLine[index];
    if (char === '"' && headerLine[index + 1] === '"') index += 1;
    else if (char === '"') quoted = !quoted;
    else if (char === "," && !quoted) count += 1;
  }
  return count;
}

const text = await fs.readFile(csvPath, "utf8");
const sheetName = "coreA_batch04_ai_extract";
const workbook = await Workbook.fromCSV(text, { sheetName });
const sheet = workbook.worksheets.getItem(sheetName);
const lines = text.trimEnd().split(/\r?\n/);
const headers = lines[0].replace(/^\uFEFF/, "").split(",");
const rows = lines.length;
const columns = countColumns(lines[0]);
const last = columnName(columns - 1);
sheet.showGridLines = false;
sheet.freezePanes.freezeRows(1);
sheet.getRange(`A1:${last}1`).format = {
  fill: "#155E75",
  font: { bold: true, color: "#FFFFFF" },
  wrapText: true,
  horizontalAlignment: "center",
  verticalAlignment: "center",
};
sheet.getRange(`A1:${last}1`).format.rowHeight = 46;
sheet.getRange(`A2:${last}${rows}`).format = { wrapText: true, verticalAlignment: "top" };
sheet.getRange(`A2:${last}${rows}`).format.rowHeight = 102;
for (let index = 0; index < columns; index += 1) {
  const letter = columnName(index);
  const header = headers[index] ?? "";
  let width = 19;
  if (header === "title" || header.includes("reason_zh") || header.includes("summary_zh") || header.includes("structure_or_variables_zh") || header.includes("limitation") || header.includes("implication")) width = 46;
  else if (header.includes("path")) { width = 38; sheet.getRange(`${letter}2:${letter}${rows}`).format.wrapText = false; }
  else if (header.includes("evidence_layer") || header.includes("structural_family") || header.includes("cross_cutting_tags") || header.includes("status")) width = 34;
  else if (header.includes("evidence_location") || header.includes("scope_risk")) width = 34;
  else if (header.includes("road_environment") || header.includes("data_source") || header.includes("evaluation")) width = 38;
  else if (header === "authors" || header === "venue") width = 28;
  sheet.getRange(`${letter}:${letter}`).format.columnWidth = width;
}
try { sheet.tables.add(`A1:${last}${rows}`, true, "CoreABatch04AIExtractTable"); } catch {}
const inspection = await workbook.inspect({
  kind: "table",
  range: `${sheetName}!A1:${columnName(Math.min(columns, 14) - 1)}${Math.min(rows, 8)}`,
  include: "values,formulas",
  tableMaxRows: 8,
  tableMaxCols: Math.min(columns, 14),
  tableMaxCellChars: 80,
});
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 30 },
  summary: "core A extraction batch 04 formula error scan",
});
await fs.mkdir(path.dirname(previewPath), { recursive: true });
const preview = await workbook.render({
  sheetName,
  range: `A1:${columnName(Math.min(columns, 14) - 1)}${Math.min(rows, 8)}`,
  scale: 1,
  format: "png",
});
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(`exported=${outputPath};rows=${rows - 1};cols=${columns}`);
console.log(inspection.ndjson);
console.log(errors.ndjson);
