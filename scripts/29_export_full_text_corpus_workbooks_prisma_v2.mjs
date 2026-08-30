import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const projectRoot = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const processed = path.join(projectRoot, "data", "processed", "prisma_v2");
const masterCsv = path.join(processed, "full_text_corpus_master_prisma_v2.csv");
const queueCsv = path.join(processed, "full_text_markdown_conversion_queue_prisma_v2.csv");
const masterXlsx = path.join(processed, "full_text_corpus_master_prisma_v2.xlsx");
const queueXlsx = path.join(processed, "full_text_markdown_conversion_queue_prisma_v2.xlsx");
const previewDir = path.join(projectRoot, "outputs", "logs", "prisma_v2", "workbook_previews");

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

function columnIndex(name) {
  let value = 0;
  for (const char of name) {
    value = value * 26 + (char.charCodeAt(0) - 64);
  }
  return value - 1;
}

async function buildWorkbook(csvPath, sheetName, outputPath, previewName) {
  const csvText = await fs.readFile(csvPath, "utf8");
  const workbook = await Workbook.fromCSV(csvText, { sheetName });
  const sheet = workbook.worksheets.getItem(sheetName);
  const used = sheet.getUsedRange();
  const inspection = await workbook.inspect({
    kind: "table",
    range: `${sheetName}!A1:Q6`,
    include: "values,formulas",
    tableMaxRows: 6,
    tableMaxCols: 17,
    tableMaxCellChars: 80,
  });
  const lines = csvText.trimEnd().split("\n");
  const headerCount = lines[0].split(",").length;
  const rowCount = lines.length;
  const lastCol = columnName(headerCount - 1);
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
  sheet.getRange(`A1:${lastCol}1`).format = {
    fill: "#146B65",
    font: { bold: true, color: "#FFFFFF" },
    wrapText: true,
    horizontalAlignment: "center",
    verticalAlignment: "center",
  };
  sheet.getRange(`A1:${lastCol}1`).format.rowHeight = 34;
  sheet.getRange(`A2:${lastCol}${rowCount}`).format = {
    wrapText: true,
    verticalAlignment: "top",
  };
  const widths = {
    A: 14, B: 25, C: 23, D: 25, E: 29, F: 46, G: 31, H: 10, I: 26,
    J: 26, K: 48, L: 42, M: 48, N: 24, O: 33, P: 25, Q: 35,
    R: 26, S: 50, T: 50, U: 22, V: 28, W: 28, X: 32,
  };
  for (const [col, width] of Object.entries(widths)) {
    if (columnIndex(col) < headerCount) {
      sheet.getRange(`${col}:${col}`).format.columnWidth = width;
    }
  }
  try {
    const table = sheet.tables.add(`A1:${lastCol}${rowCount}`, true, `${sheetName.replace(/[^A-Za-z0-9]/g, "")}Table`);
    table.showBandedColumns = false;
    table.showFilterButton = true;
  } catch {
    // Export remains valid without a formal table if the importer created one.
  }
  const errors = await workbook.inspect({
    kind: "match",
    searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
    options: { useRegex: true, maxResults: 20 },
    summary: "formula error scan",
  });
  await fs.mkdir(previewDir, { recursive: true });
  const preview = await workbook.render({
    sheetName,
    range: `A1:${lastCol}${Math.min(rowCount, 12)}`,
    scale: 1,
    format: "png",
  });
  await fs.writeFile(path.join(previewDir, previewName), new Uint8Array(await preview.arrayBuffer()));
  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(outputPath);
  console.log(`exported=${outputPath}`);
  console.log(inspection.ndjson);
  console.log(errors.ndjson);
}

await buildWorkbook(masterCsv, "full_text_corpus_master", masterXlsx, "full_text_corpus_master_preview.png");
await buildWorkbook(queueCsv, "markdown_conversion_queue", queueXlsx, "markdown_conversion_queue_preview.png");
