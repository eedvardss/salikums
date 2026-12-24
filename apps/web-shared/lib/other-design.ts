/** "/page" or "/page/[id]", and where the other design shows something comparable. */
export type PageOfOneDesign = { page: string; nearest: string };

/**
 * Pages that only one design has. Empty while both designs have the same pages;
 * tests/other-design.test.mjs fails when a page is added to one of them and not listed here.
 */
export const pagesOfOneDesign: PageOfOneDesign[] = [];

const matches = (page: string, pathname: string) => {
  const names = page.split("/");
  const parts = pathname.replace(/(.)\/$/, "$1").split("/");
  return (
    names.length === parts.length &&
    names.every((name, i) => name.startsWith("[") || name === parts[i])
  );
};

/** The address of the page a visitor is on, in the other design. */
export function otherDesignAddress(
  site: string,
  { pathname, search = "", hash = "" }: Partial<Location>,
  exceptions = pagesOfOneDesign,
) {
  const missing = exceptions.find(({ page }) => matches(page, pathname ?? "/"));
  const path = missing ? missing.nearest : `${pathname}${search}${hash}`;
  return `${site.replace(/\/+$/, "")}${path}`;
}
