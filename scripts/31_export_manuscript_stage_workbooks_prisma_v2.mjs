import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const extracted = path.join(root, "data", "extracted", "prisma_v2");
const previewDir = path.join(root, "outputs", "logs", "prisma_v2", "workbook_previews");

const exports = [
  ["human_full_text_assessment_register_226_prisma_v2", "human_full_text_226"],
  ["supplementary_full_text_assessment_register_prisma_v2", "supplementary"],
  ["merged_full_text_assessment_register_prisma_v2", "merged_assessment"],
  ["validated_core_A_extraction_matrix_prisma_v2", "core_A_extraction"],
  ["supporting_evidence_register_core_B_secondary_contextual_prisma_v2", "supporting_evidence"],
  ["protocol_exclusions_and_pending_full_text_register_prisma_v2", "excluded_pending"],
  ["ai_markdown_extraction_recommendations_prisma_v2", "ai_first_pass"],
  ["lead_reviewer_next_confirmation_queue_prisma_v2", "next_confirmation"],
];

function colName(index) {
  let current = index + 1;
  let result = "";
  while (current) {
    const remainder = (current - 1) % 26;
    result = String.fromCharCode(65 + remainder) + result;
    current = Math.floor((current - 1) / 26);
  }
  return result;
}

function csvColumnCount(csvText) {
  const firstLine = csvText.replace(/^\uFEFF/, "").split(/\r?\n/, 1)[0];
  let inQuote = false;
  let count = 1;
  for (let i = 0; i < firstLine.length; i += 1) {
    const char = firstLine[i];
    if (char === '"' && firstLine[i + 1] === '"') {
      i += 1;
    } else if (char === '"') {
      inQuote = !inQuote;
    } else if (char === "," && !inQuote) {
      count += 1;
    }
  }
  return count;
}

async function exportWorkbook(baseName, sheetName) {
  const csvPath = path.join(extracted, `${baseName}.csv`);
  const xlsxPath = path.join(extracted, `${baseName}.xlsx`);
  const csvText = await fs.readFile(csvPath, "utf8");
  const workbook = await Workbook.fromCSV(csvText, { sheetName });
  const sheet = workbook.worksheets.getItem(sheetName);
  const rows = csvText.trimEnd().split(/\r?\n/).length;
  const columns = csvColumnCount(csvText);
  const headers = csvText.replace(/^\uFEFF/, "").split(/\r?\n/, 1)[0].split(",");
  const lastCol = colName(columns - 1);
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
  sheet.getRange(`A1:${lastCol}1`).format = {
    fill: "#155E63",
    font: { bold: true, color: "#FFFFFF" },
    wrapText: true,
    horizontalAlignment: "center",
    verticalAlignment: "center",
  };
  sheet.getRange(`A1:${lastCol}1`).format.rowHeight = 36;
  if (rows > 1) {
    sheet.getRange(`A2:${lastCol}${rows}`).format = {
      wrapText: true,
      verticalAlignment: "top",
    };
    sheet.getRange(`A2:${lastCol}${rows}`).format.rowHeight = 46;
  }
  for (let column = 0; column < columns; column += 1) {
    const name = colName(column);
    const header = headers[column] ?? "";
    let width = 18;
    if (header.includes("title") || header.includes("reason") || header.includes("summary")) {
      width = 40;
    } else if (header.includes("path") || header.includes("evidence_anchor")) {
      width = 38;
      if (rows > 1) {
        sheet.getRange(`${name}2:${name}${rows}`).format.wrapText = false;
      }
    } else if (
      header.includes("decision")
      || header.includes("status")
      || header.includes("evidence_layer")
      || header.includes("family")
      || header.includes("tags")
    ) {
      width = 30;
    } else if (header === "authors" || header === "venue") {
      width = 28;
    }
    sheet.getRange(`${name}:${name}`).format.columnWidth = width;
  }
  try {
    const tableName = `${sheetName.replace(/[^A-Za-z0-9]/g, "")}Table`;
    sheet.tables.add(`A1:${lastCol}${rows}`, true, tableName);
  } catch {
    // A readable filtered worksheet remains valid if formal table creation is unavailable.
  }
  if (rows > 1) {
    sheet.getRange(`A2:${lastCol}${rows}`).format = {
      wrapText: true,
      verticalAlignment: "top",
    };
    for (let column = 0; column < columns; column += 1) {
      const name = colName(column);
      const header = headers[column] ?? "";
      if (header.includes("path") || header.includes("evidence_anchor")) {
        sheet.getRange(`${name}2:${name}${rows}`).format = {
          wrapText: false,
          verticalAlignment: "top",
        };
      }
    }
    sheet.getRange(`A2:${lastCol}${rows}`).format.rowHeight = 38;
  }
  const inspection = await workbook.inspect({
    kind: "table",
    range: `${sheetName}!A1:${colName(Math.min(columns, 12) - 1)}${Math.min(rows, 5)}`,
    include: "values,formulas",
    tableMaxRows: 5,
    tableMaxCols: Math.min(columns, 12),
    tableMaxCellChars: 70,
  });
  const errors = await workbook.inspect({
    kind: "match",
    searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
    options: { useRegex: true, maxResults: 30 },
    summary: `${sheetName} formula error scan`,
  });
  await fs.mkdir(previewDir, { recursive: true });
  const preview = await workbook.render({
    sheetName,
    range: `A1:${colName(Math.min(columns, 10) - 1)}${Math.min(rows, 12)}`,
    scale: 1,
    format: "png",
  });
  await fs.writeFile(
    path.join(previewDir, `${baseName}_preview.png`),
    new Uint8Array(await preview.arrayBuffer()),
  );
  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(xlsxPath);
  console.log(`exported=${xlsxPath};rows=${rows - 1};cols=${columns}`);
  console.log(inspection.ndjson);
  console.log(errors.ndjson);
}

for (const [baseName, sheetName] of exports) {
  await exportWorkbook(baseName, sheetName);
}
