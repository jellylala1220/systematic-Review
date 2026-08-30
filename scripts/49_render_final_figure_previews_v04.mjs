import fs from "node:fs/promises";
import path from "node:path";
import sharp from "sharp";

const root = path.resolve(import.meta.dirname, "..");
const figureDir = path.join(root, "outputs", "figures", "prisma_v2");
const previewDir = path.join(
  root,
  "outputs",
  "logs",
  "prisma_v2",
  "figure_previews_v04_maturity_architecture",
);
const figureNames = [
  "figure1_prisma_flow_final_lead_confirmed_prisma_v2",
  "figure2_core_A_structural_evolution_timeline_prisma_v2",
  "figure3_next_generation_bpr_vdf_framework_prisma_v2",
];

await fs.mkdir(previewDir, { recursive: true });

for (const baseName of figureNames) {
  const svgPath = path.join(figureDir, `${baseName}.svg`);
  const pngPath = path.join(previewDir, `${baseName}.png`);
  const metadata = await sharp(svgPath).metadata();
  await sharp(svgPath).png().toFile(pngPath);
  console.log(
    `rendered=${pngPath};width=${metadata.width};height=${metadata.height}`,
  );
}
