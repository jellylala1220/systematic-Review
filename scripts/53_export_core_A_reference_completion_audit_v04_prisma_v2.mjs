import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const root = path.resolve(import.meta.dirname, "..");
const extractedDir = path.join(root, "data", "extracted", "prisma_v2");
const previewDir = path.join(root, "outputs", "logs", "prisma_v2", "workbook_previews");
const csvPath = path.join(
  extractedDir,
  "core_A_reference_completion_audit_v04_pending_bibliographic_confirmation_prisma_v2.csv",
);
const outputPath = csvPath.replace(/\.csv$/, ".xlsx");
const previewPath = path.join(previewDir, "core_A_reference_completion_audit_v04_preview.png");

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
    const character = text[i];
    if (character === '"' && quoted && text[i + 1] === '"') {
      value += '"';
      i += 1;
    } else if (character === '"') {
      quoted = !quoted;
    } else if (character === "," && !quoted) {
      row.push(value);
      value = "";
    } else if ((character === "\n" || character === "\r") && !quoted) {
      if (character === "\r" && text[i + 1] === "\n") i += 1;
      row.push(value);
      if (row.some((cell) => cell.length > 0)) rows.push(row);
      row = [];
      value = "";
    } else {
      value += character;
    }
  }
  if (value.length > 0 || row.length > 0) {
    row.push(value);
    rows.push(row);
  }
  rows[0][0] = rows[0][0].replace(/^\uFEFF/, "");
  return rows;
}

const auditRows = parseCSV(await fs.readFile(csvPath, "utf8"));
const workbook = Workbook.create();
const dataSheet = workbook.worksheets.add("Core_A_reference_audit");
const lastColumn = columnName(auditRows[0].length - 1);
const lastRow = auditRows.length;

dataSheet.getRange(`A1:${lastColumn}${lastRow}`).values = auditRows;
dataSheet.showGridLines = false;
dataSheet.freezePanes.freezeRows(1);
dataSheet.getRange(`A1:${lastColumn}1`).format = {
  fill: "#333333",
  font: { bold: true, color: "#FFFFFF", name: "Times New Roman" },
  wrapText: true,
  horizontalAlignment: "center",
  verticalAlignment: "center",
};
dataSheet.getRange(`A1:${lastColumn}1`).format.rowHeight = 42;
dataSheet.getRange(`A2:${lastColumn}${lastRow}`).format = {
  font: { name: "Times New Roman", size: 10 },
  wrapText: true,
  verticalAlignment: "top",
};
dataSheet.getRange(`A2:${lastColumn}${lastRow}`).format.rowHeight = 54;

const widths = [17, 22, 27, 35, 35, 10, 48, 32, 29, 30, 18, 28, 56, 60, 40, 50, 28, 42];
widths.forEach((width, index) => {
  dataSheet.getRange(`${columnName(index)}:${columnName(index)}`).format.columnWidth = width;
});
try {
  dataSheet.tables.add(`A1:${lastColumn}${lastRow}`, true, "CoreAReferenceAudit");
} catch {}

const summarySheet = workbook.worksheets.add("Reference_summary");
summarySheet.showGridLines = false;
summarySheet.getRange("A1:D1").values = [["Core A primary-study bibliography completion register", "", "", ""]];
summarySheet.getRange("A1:D1").format = {
  fill: "#333333",
  font: { bold: true, color: "#FFFFFF", size: 15, name: "Times New Roman" },
  verticalAlignment: "center",
};
summarySheet.getRange("A1:D1").format.rowHeight = 34;
summarySheet.getRange("A3:B8").values = [
  ["Metric", "Count"],
  ["Lead-confirmed Core A primary studies", null],
  ["Listed in current working reference section", null],
  ["Not yet listed in current reference section", null],
  ["DOI available in stored metadata", null],
  ["DOI not recorded in stored metadata", null],
];
summarySheet.getRange("B4").formulas = [["=COUNTA(Core_A_reference_audit!A2:A57)"]];
summarySheet.getRange("B5").formulas = [['=COUNTIF(Core_A_reference_audit!K2:K57,"yes")']];
summarySheet.getRange("B6").formulas = [['=COUNTIF(Core_A_reference_audit!K2:K57,"no")']];
summarySheet.getRange("B7").formulas = [['=COUNTIF(Core_A_reference_audit!J2:J57,"stored_doi_available")']];
summarySheet.getRange("B8").formulas = [['=COUNTIF(Core_A_reference_audit!J2:J57,"doi_not_recorded_requires_bibliographic_check")']];
summarySheet.getRange("A3:B3").format = {
  fill: "#D9D9D9",
  font: { bold: true, name: "Times New Roman" },
};
summarySheet.getRange("A4:B8").format = {
  font: { name: "Times New Roman", size: 11 },
  verticalAlignment: "center",
};
summarySheet.getRange("B4:B8").format = {
  font: { bold: true, name: "Times New Roman", size: 12 },
  horizontalAlignment: "center",
};
summarySheet.getRange("A10:D15").values = [
  ["Use and status", "", "", ""],
  ["Purpose", "Bibliographic verification for all 56 lead-confirmed Core A studies before submission.", "", ""],
  ["Not a screening decision", "No evidence layer or included count is altered by this workbook.", "", ""],
  ["Citation draft status", "Draft strings are derived from stored metadata and require final lead-reviewer check.", "", ""],
  ["Fields to complete", "lead_reviewer_corrected_citation; lead_reviewer_reference_confirmation; lead_reviewer_notes.", "", ""],
  ["DOI boundary", "Missing stored DOI is a verification item, not an exclusion criterion.", "", ""],
];
summarySheet.getRange("A10:D10").format = {
  fill: "#D9D9D9",
  font: { bold: true, name: "Times New Roman", size: 12 },
};
summarySheet.getRange("A11:D15").format = {
  font: { name: "Times New Roman", size: 11 },
  wrapText: true,
  verticalAlignment: "top",
};
summarySheet.getRange("A11:D15").format.rowHeight = 60;
summarySheet.getRange("A:A").format.columnWidth = 34;
summarySheet.getRange("B:B").format.columnWidth = 82;
summarySheet.getRange("C:D").format.columnWidth = 18;
summarySheet.freezePanes.freezeRows(3);

const summaryInspection = await workbook.inspect({
  kind: "table",
  range: "Reference_summary!A3:B8",
  include: "values,formulas",
  tableMaxRows: 8,
  tableMaxCols: 2,
});
const auditInspection = await workbook.inspect({
  kind: "table",
  range: "Core_A_reference_audit!A1:R5",
  include: "values,formulas",
  tableMaxRows: 5,
  tableMaxCols: 18,
  tableMaxCellChars: 90,
});
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 30 },
  summary: "Reference completion workbook formula-error scan",
});

await fs.mkdir(previewDir, { recursive: true });
const preview = await workbook.render({
  sheetName: "Reference_summary",
  range: "A1:D15",
  scale: 1.2,
  format: "png",
});
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
const exported = await SpreadsheetFile.exportXlsx(workbook);
await exported.save(outputPath);

console.log(`exported=${outputPath};records=${lastRow - 1};columns=${auditRows[0].length}`);
console.log(summaryInspection.ndjson);
console.log(auditInspection.ndjson);
console.log(errors.ndjson);
