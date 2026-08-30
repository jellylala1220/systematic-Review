import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const extracted = path.join(projectRoot, "data", "extracted", "prisma_v2");
const tables = path.join(projectRoot, "outputs", "tables", "prisma_v2");
const v06 = path.join(projectRoot, "outputs", "revisions", "v06_submission_candidate");
const previewDir = path.join(v06, "workbook_previews");

function columnName(index) {
  let value = index + 1;
  let name = "";
  while (value > 0) {
    const remainder = (value - 1) % 26;
    name = String.fromCharCode(65 + remainder) + name;
    value = Math.floor((value - 1) / 26);
  }
  return name;
}

async function exportStyledWorkbook({ csvPath, sheetName, outputPath, previewName, widths }) {
  const csvText = await fs.readFile(csvPath, "utf8");
  const workbook = await Workbook.fromCSV(csvText, { sheetName });
  const sheet = workbook.worksheets.getItem(sheetName);
  const lines = csvText.trimEnd().split(/\r?\n/);
  const headerCount = lines[0].split(",").length;
  const rowCount = lines.length;
  const lastCol = columnName(headerCount - 1);
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
  sheet.getRange(`A1:${lastCol}1`).format = {
    fill: "#303030",
    font: { bold: true, color: "#FFFFFF", name: "Times New Roman", size: 10 },
    wrapText: true,
    horizontalAlignment: "center",
    verticalAlignment: "center",
  };
  sheet.getRange(`A1:${lastCol}1`).format.rowHeight = 34;
  if (rowCount > 1) {
    sheet.getRange(`A2:${lastCol}${rowCount}`).format = {
      wrapText: true,
      verticalAlignment: "top",
      font: { name: "Times New Roman", size: 10 },
    };
  }
  widths.forEach((width, index) => {
    if (index < headerCount) {
      const col = columnName(index);
      sheet.getRange(`${col}:${col}`).format.columnWidth = width;
    }
  });
  try {
    const tableName = `${sheetName.replace(/[^A-Za-z0-9]/g, "")}Table`;
    const table = sheet.tables.add(`A1:${lastCol}${rowCount}`, true, tableName);
    table.showBandedColumns = false;
    table.showFilterButton = true;
  } catch {
    // Export remains usable if CSV import already introduced a table.
  }
  const errors = await workbook.inspect({
    kind: "match",
    searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
    options: { useRegex: true, maxResults: 20 },
    summary: "formula error scan",
  });
  const preview = await workbook.render({
    sheetName,
    range: `A1:${lastCol}${Math.min(rowCount, 10)}`,
    scale: 1,
    format: "png",
  });
  await fs.mkdir(previewDir, { recursive: true });
  await fs.writeFile(path.join(previewDir, previewName), new Uint8Array(await preview.arrayBuffer()));
  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(outputPath);
  console.log(`exported=${outputPath}`);
  console.log(errors.ndjson);
}

await exportStyledWorkbook({
  csvPath: path.join(extracted, "core_A_evidence_maturity_lead_approved_final_prisma_v2.csv"),
  sheetName: "approved_maturity_coding",
  outputPath: path.join(extracted, "core_A_evidence_maturity_lead_approved_final_prisma_v2.xlsx"),
  previewName: "core_A_maturity_preview.png",
  widths: [18, 40, 10, 28, 18, 18, 18, 18, 18, 18, 50, 32, 44, 28, 40, 50, 16],
});

await exportStyledWorkbook({
  csvPath: path.join(tables, "table3_evidence_maturity_matrix_final_prisma_v2.csv"),
  sheetName: "table3_maturity",
  outputPath: path.join(tables, "table3_evidence_maturity_matrix_final_prisma_v2.xlsx"),
  previewName: "table3_maturity_preview.png",
  widths: [34, 10, 16, 16, 16, 18, 22, 22, 52, 32],
});

await exportStyledWorkbook({
  csvPath: path.join(v06, "core_A_complete_bibliography_v06.csv"),
  sheetName: "core_A_bibliography",
  outputPath: path.join(v06, "core_A_complete_bibliography_v06.xlsx"),
  previewName: "core_A_bibliography_preview.png",
  widths: [18, 23, 22, 28, 35, 10, 50, 28, 28, 28, 36, 24, 38, 44, 32, 10, 18, 65, 48],
});

await exportStyledWorkbook({
  csvPath: path.join(tables, "tableS1_core_A_complete_bibliography_v06.csv"),
  sheetName: "tableS1_core_A",
  outputPath: path.join(tables, "tableS1_core_A_complete_bibliography_v06.xlsx"),
  previewName: "tableS1_bibliography_preview.png",
  widths: [18, 23, 22, 28, 35, 10, 50, 28, 28, 28, 36, 24, 38, 44, 32, 10, 18, 65, 48],
});
