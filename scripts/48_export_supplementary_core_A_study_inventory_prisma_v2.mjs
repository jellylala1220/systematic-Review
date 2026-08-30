import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const csvPath = path.join(root, "outputs", "tables", "prisma_v2", "tableS1_confirmed_core_A_study_inventory_prisma_v2.csv");
const outputPath = csvPath.replace(/\.csv$/, ".xlsx");
const previewPath = path.join(
  root,
  "outputs",
  "logs",
  "prisma_v2",
  "workbook_previews",
  "tableS1_confirmed_core_A_study_inventory_prisma_v2_preview.png",
);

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

function parseHeader(line) {
  const fields = [];
  let field = "";
  let quoted = false;
  for (let index = 0; index < line.length; index += 1) {
    const char = line[index];
    if (char === '"' && quoted && line[index + 1] === '"') {
      field += '"';
      index += 1;
    } else if (char === '"') {
      quoted = !quoted;
    } else if (char === "," && !quoted) {
      fields.push(field);
      field = "";
    } else {
      field += char;
    }
  }
  fields.push(field);
  return fields;
}

const csvText = await fs.readFile(csvPath, "utf8");
const sheetName = "Core_A_study_inventory";
const workbook = await Workbook.fromCSV(csvText, { sheetName });
const sheet = workbook.worksheets.getItem(sheetName);
const lines = csvText.trimEnd().split(/\r?\n/);
const headers = parseHeader(lines[0].replace(/^\uFEFF/, ""));
const rows = lines.length;
const columns = headers.length;
const last = columnName(columns - 1);

sheet.showGridLines = false;
sheet.freezePanes.freezeRows(1);
sheet.getRange(`A1:${last}1`).format = {
  fill: "#124A5A",
  font: { bold: true, color: "#FFFFFF" },
  wrapText: true,
  horizontalAlignment: "center",
  verticalAlignment: "center",
};
sheet.getRange(`A1:${last}1`).format.rowHeight = 40;
sheet.getRange(`A2:${last}${rows}`).format = { wrapText: true, verticalAlignment: "top" };
sheet.getRange(`A2:${last}${rows}`).format.rowHeight = 44;

for (let index = 0; index < columns; index += 1) {
  const letter = columnName(index);
  const header = headers[index] ?? "";
  let width = 18;
  if (header === "title") width = 48;
  else if (header === "authors" || header === "venue") width = 30;
  else if (header.includes("structural_family") || header.includes("cross_cutting")) width = 35;
  else if (header.includes("identification") || header.includes("access_mode") || header.includes("evidence_layer")) width = 29;
  else if (header === "doi") width = 28;
  else if (header.includes("status")) width = 25;
  sheet.getRange(`${letter}:${letter}`).format.columnWidth = width;
}

try {
  sheet.tables.add(`A1:${last}${rows}`, true, "ConfirmedCoreAStudyInventory");
} catch {}

const inspection = await workbook.inspect({
  kind: "table",
  range: `${sheetName}!A1:${last}${Math.min(rows, 8)}`,
  include: "values,formulas",
  tableMaxRows: 8,
  tableMaxCols: columns,
  tableMaxCellChars: 90,
});
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 30 },
  summary: "Supplementary Table S1 formula error scan",
});
await fs.mkdir(path.dirname(previewPath), { recursive: true });
const preview = await workbook.render({
  sheetName,
  range: `A1:${last}${Math.min(rows, 12)}`,
  scale: 1,
  format: "png",
});
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);

console.log(`exported=${outputPath};records=${rows - 1};columns=${columns}`);
console.log(inspection.ndjson);
console.log(errors.ndjson);
