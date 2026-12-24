// Whether the filter panel of /ebd narrows the EBD list. The Prüfidentifikator lookup is not one
// of them: its chip is always in view.
export const hasActiveFilter = (
  roles: string[],
  chapters: string[],
  section: string,
) => roles.length > 0 || chapters.length > 0 || section !== "";
