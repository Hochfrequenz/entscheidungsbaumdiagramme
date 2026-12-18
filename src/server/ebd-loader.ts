import { readdirSync, readFileSync } from "fs";
import { join } from "path";

import {
  FV2504_MISSING_EBD,
  FV2504_MISSING_EBD_CODES,
} from "#lib/data/missing-ebds.ts";
import type { EbdNameExtended, MetaData } from "#lib/types/metadata.ts";

import { EXCLUDED_FORMAT_VERSIONS } from "./excluded-format-versions";

let ebdFiles: Record<string, string[]> | null = null;
let ebdFullName: Record<string, EbdNameExtended[]> | null = null;
let ebdMetadata: Record<string, Record<string, MetaData>> | null = null;

// only E_dddd.json are EBD tables; the format version directories also contain
// other JSON files (index.json, pruefi_to_key.json, pruefi_to_keys.json, export_report.json, *.schema.json, E_dddd.outcomes.json)
function isEbdTableFile(fileName: string): boolean {
  return /^E_\d{4}\.json$/.test(fileName);
}

// fetches EBD files and associated metadata
function getEbds(): Record<string, string[]> {
  if (ebdFiles) return ebdFiles;

  const staticPath = join(process.cwd(), "static", "ebd");
  const ebds: Record<string, string[]> = {};

  try {
    const formatVersions = readdirSync(staticPath, { withFileTypes: true })
      .filter(
        (dirent) =>
          dirent.isDirectory() &&
          dirent.name.startsWith("FV") &&
          !(EXCLUDED_FORMAT_VERSIONS as string[]).includes(dirent.name),
      )
      .map((dirent) => dirent.name);

    for (const formatVersion of formatVersions) {
      const versionPath = join(staticPath, formatVersion);
      const files = readdirSync(versionPath);

      ebds[formatVersion] = files
        .filter((file) => file.endsWith(".svg"))
        .map((file) => file.replace(".svg", ""))
        .sort((a, b) => a.localeCompare(b));

      // include hardcoded missing EBDs in sorting algorithm
      if (formatVersion === "FV2504") {
        ebds[formatVersion] = [
          ...ebds[formatVersion],
          ...FV2504_MISSING_EBD_CODES,
        ].sort((a, b) => a.localeCompare(b));
      }
    }

    ebdFiles = ebds;
    return ebds;
  } catch (error) {
    console.error("error reading EBDs from submodule:", error);
    return {};
  }
}

// Export function for SSG
export function getEbdFiles(): Record<string, string[]> {
  return getEbds();
}

// export function for UI, including EBDs and associated metadata
export function getEbdNames(): Record<string, EbdNameExtended[]> {
  if (ebdFullName) return ebdFullName;

  const ebds = getEbds();
  const result: Record<string, EbdNameExtended[]> = {};

  for (const [formatVersion, ebdCodes] of Object.entries(ebds)) {
    const versionPath = join(process.cwd(), "static", "ebd", formatVersion);

    result[formatVersion] = ebdCodes.map((ebdCode) => {
      let ebd_name = ebdCode; // by default, display ebd_code if ebd_name is n/a

      // include names of hardcoded missing EBDs of FV2504
      if (formatVersion === "FV2504") {
        const missingEbd = FV2504_MISSING_EBD.find(
          (ebd) => ebd.ebd_code === ebdCode,
        );
        if (missingEbd) {
          return { ...missingEbd, pruefidentifikatoren: [] };
        }
      }

      let pruefidentifikatoren: string[] = [];
      try {
        const jsonPath = join(versionPath, `${ebdCode}.json`);
        const parseMetaData = JSON.parse(
          readFileSync(jsonPath, "utf-8"),
        ) as MetaData;
        // if ebd_name != n/a, show ebd_name instead of ebd_code
        if (parseMetaData.metadata.ebd_name?.trim()) {
          ebd_name = `${parseMetaData.metadata.ebd_name}`;
        }
        if (parseMetaData.metadata.pruefidentifikatoren) {
          pruefidentifikatoren =
            parseMetaData.metadata.pruefidentifikatoren.map(
              (p) => p.pruefidentifikator,
            );
        }
      } catch (error) {
        console.warn(`no metadata available for ${ebdCode}: ${error}`);
      }

      return { ebd_code: ebdCode, ebd_name, pruefidentifikatoren };
    });
  }

  ebdFullName = result;
  return result;
}

export function getEbdMetadata(): Record<string, Record<string, MetaData>> {
  if (ebdMetadata) return ebdMetadata;

  const ebds = getEbds();
  const metadata: Record<string, Record<string, MetaData>> = {};

  for (const formatVersion of Object.keys(ebds)) {
    const versionPath = join(process.cwd(), "static", "ebd", formatVersion);
    metadata[formatVersion] = {};

    try {
      const files = readdirSync(versionPath);
      const jsonFiles = files.filter(isEbdTableFile);

      for (const jsonFile of jsonFiles) {
        const ebdCode = jsonFile.replace(".json", "");
        const jsonPath = join(versionPath, jsonFile);
        try {
          const parseMetaData = JSON.parse(
            readFileSync(jsonPath, "utf-8"),
          ) as MetaData;
          metadata[formatVersion][ebdCode] = parseMetaData;
        } catch (error) {
          console.warn(`no metadata available for ${ebdCode}: ${error}`);
        }
      }
    } catch (error) {
      console.error(`error reading metadata for ${formatVersion}:`, error);
    }
  }

  ebdMetadata = metadata;
  return metadata;
}

// fetches available roles from EBD metadata for a given format version
function getRolesForFormatVersion(formatVersion: string): string[] {
  const staticPath = join(process.cwd(), "static", "ebd");
  const versionPath = join(staticPath, formatVersion);
  const roles = new Set<string>();

  try {
    const files = readdirSync(versionPath);
    const jsonFiles = files.filter(isEbdTableFile);

    for (const jsonFile of jsonFiles) {
      const jsonPath = join(versionPath, jsonFile);
      const metadata = JSON.parse(readFileSync(jsonPath, "utf-8")) as MetaData;
      if (metadata.metadata.role?.trim()) {
        roles.add(metadata.metadata.role);
      }
    }

    return Array.from(roles).sort();
  } catch (error) {
    console.error(`no roles avaialble for ${formatVersion}:`, error);
    return [];
  }
}

export function getRoles(): Record<string, string[]> {
  const ebds = getEbds();
  const roles: Record<string, string[]> = {};

  for (const formatVersion of Object.keys(ebds)) {
    roles[formatVersion] = getRolesForFormatVersion(formatVersion);
  }

  return roles;
}

function getChaptersForFormatVersion(formatVersion: string): string[] {
  const staticPath = join(process.cwd(), "static", "ebd");
  const versionPath = join(staticPath, formatVersion);
  const chapters = new Set<string>();

  try {
    const files = readdirSync(versionPath);
    const jsonFiles = files.filter(isEbdTableFile);

    for (const jsonFile of jsonFiles) {
      const jsonPath = join(versionPath, jsonFile);
      const metadata = JSON.parse(readFileSync(jsonPath, "utf-8")) as MetaData;
      if (metadata.metadata.chapter?.trim()) {
        chapters.add(metadata.metadata.chapter);
      }
    }

    return Array.from(chapters).sort();
  } catch (error) {
    console.error(`no chapters available for ${formatVersion}:`, error);
    return [];
  }
}

export function getChapters(): Record<string, string[]> {
  const ebds = getEbds();
  const chapters: Record<string, string[]> = {};

  for (const formatVersion of Object.keys(ebds)) {
    chapters[formatVersion] = getChaptersForFormatVersion(formatVersion);
  }

  return chapters;
}
