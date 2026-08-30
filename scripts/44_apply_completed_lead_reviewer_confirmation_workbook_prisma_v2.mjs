import crypto from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import { FileBlob, SpreadsheetFile } from "@oai/artifact-tool";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const sourcePath = path.join(root, "data", "extracted", "prisma_v2", "lead_reviewer_final_evidence_confirmation_master_prisma_v2.xlsx");
const payloadPath = path.join(root, "outputs", "logs", "prisma_v2", "lead_reviewer_confirmation_completion_payload_prisma_v2.json");
const previewPath = path.join(root, "outputs", "logs", "prisma_v2", "workbook_previews", "lead_reviewer_final_evidence_confirmation_master_completed_prisma_v2_preview.png");
const temporaryPath = sourcePath.replace(/\.xlsx$/, ".completed_pending_replace.xlsx");
const sheetName = "final_evidence_confirmation";

function sha256(buffer) {
  return crypto.createHash("sha256").update(buffer).digest("hex");
}

const payload = JSON.parse(await fs.readFile(payloadPath, "utf8"));
const sourceBytes = await fs.readFile(sourcePath);
if (sha256(sourceBytes) !== payload.source_xlsx_sha256) {
  throw new Error("Official workbook changed after completion payload was prepared; refusing to overwrite user entries.");
}
if (payload.rows.length !== 100) {
  throw new Error(`Expected 100 payload records; got ${payload.rows.length}.`);
}
const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(sourcePath));
const sheet = workbook.worksheets.getItem(sheetName);

const updateValues = payload.rows.map((row) => [
  row.lead_reviewer_confirmed_function_or_mechanism_summary,
  row.lead_reviewer_confirmed_equation_or_evidence_note,
  row.lead_reviewer_confirmed_limitation_or_future_implication,
  row.lead_reviewer_overlap_or_duplicate_disposition,
  row.lead_reviewer_reason_or_override,
]);
sheet.getRange("AJ2:AN101").values = updateValues;
sheet.getRange("AO2:AO101").values = payload.rows.map(() => [payload.confirmation_date]);
sheet.getRange("AJ2:AN101").format = { wrapText: true, verticalAlignment: "top" };
sheet.getRange("AO2:AO101").format = { horizontalAlignment: "center", verticalAlignment: "top" };

const inspection = await workbook.inspect({
  kind: "table",
  range: `${sheetName}!AG1:AP10`,
  include: "values,formulas",
  tableMaxRows: 10,
  tableMaxCols: 10,
  tableMaxCellChars: 90,
});
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 30 },
  summary: "completed lead-reviewer workbook formula error scan",
});
await fs.mkdir(path.dirname(previewPath), { recursive: true });
const preview = await workbook.render({ sheetName, range: "AG1:AP12", scale: 1, format: "png" });
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(temporaryPath);
await fs.rename(temporaryPath, sourcePath);

console.log(`updated=${sourcePath};rows=${payload.rows.length}`);
console.log(`preview=${previewPath}`);
console.log(inspection.ndjson);
console.log(errors.ndjson);
