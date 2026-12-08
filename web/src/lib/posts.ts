import { createHash } from "node:crypto";
import posts from "@/content/posts.json";

export type Post = (typeof posts)[number];
export const approvedPosts = posts
  .filter((post) => post.approved_for_publishing && post.status === "approved")
  .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));

export function getCategory(post: Post): string {
  return post.category?.trim() || "육아용품";
}

export function getCategorySlug(category: string): string {
  if (["수유·이유용품", "컵·식기"].includes(category)) return "cups-tableware";
  if (["외출·이동용품", "여행·외출"].includes(category)) return "travel-outings";
  // Keep the existing category URL when broadening its display name.
  if (["먹거리·간식", "어린이치즈"].includes(category)) return "category-92c5de62a484";
  return `category-${createHash("sha256").update(category).digest("hex").slice(0, 12)}`;
}

export function getCategoryHref(category: string): string {
  return `/categories/${getCategorySlug(category)}/`;
}

export function getCategoryDescription(category: string): string {
  if (["수유·이유용품", "컵·식기"].includes(category)) return "수유와 이유식에 쓰는 컵, 식기 등 용품의 장점과 불편을 모았습니다.";
  if (["외출·이동용품", "여행·외출"].includes(category)) return "아이와 함께 외출하고 이동할 때 쓰는 용품의 사용평을 모았습니다.";
  if (category === "먹거리·간식") return "아이의 먹거리와 간식에 관한 상품 정보와 후기의 장단점을 모았습니다.";
  return `${category}에 관한 상품 정보와 사용평, 구매 전 살펴볼 기준을 모았습니다.`;
}

export const categories = [...new Set(approvedPosts.map(getCategory))].map((name) => ({
  name,
  slug: getCategorySlug(name),
  description: getCategoryDescription(name),
  count: approvedPosts.filter((post) => getCategory(post) === name).length,
}));

export function getRelatedPosts(post: Post): Post[] {
  const words = new Set(post.title.split(/\s+/).filter((word) => word.length > 1));
  const similarity = (other: Post) => other.title.split(/\s+/).filter((word) => words.has(word)).length;
  return approvedPosts
    .filter((other) => other.slug !== post.slug && getCategory(other) === getCategory(post))
    .sort((a, b) => similarity(b) - similarity(a));
}
