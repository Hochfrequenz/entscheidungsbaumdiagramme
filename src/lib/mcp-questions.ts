// The one question the MCP panel offers to copy. Both wordings live here so they can be
// changed in one place. The EBD key is the only variable part.

/** Used on pages without a selected EBD. Exists in the format version in force today (FV2610). */
export const MCP_QUESTION_FALLBACK_KEY = "E_0622";

// Canonical EBD key as the app writes it in the URL, e.g. E_0622. Anything else (a stale or
// hand-edited `?ebd=`) is not put into a question.
const EBD_KEY = /^E_\d+$/;

export function mcpQuestion(selectedEbd: string): string {
  const key = EBD_KEY.test(selectedEbd)
    ? selectedEbd
    : MCP_QUESTION_FALLBACK_KEY;
  return `Welche Antwortcodes kann ${key} liefern, und wann?`;
}

/** The three example questions on `/mcp-info`. The first is the panel's fallback question. */
export const MCP_INFO_QUESTIONS: readonly string[] = [
  mcpQuestion(MCP_QUESTION_FALLBACK_KEY),
  "Welche EBDs gehören zum Prüfidentifikator 55001?",
  `Wie komme ich in ${MCP_QUESTION_FALLBACK_KEY} zum Antwortcode A05?`,
];
