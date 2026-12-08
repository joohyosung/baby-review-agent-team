export const ARTICLES_PER_PAGE = 6;
export function articlePageHref(page: number): string {
  return page === 1 ? "/#articles" : `/page/${page}/#articles`;
}
