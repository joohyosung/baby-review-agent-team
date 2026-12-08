import type { MetadataRoute } from "next";
import { approvedPosts, categories, getCategoryHref } from "@/lib/posts";
import { ARTICLES_PER_PAGE, articlePageHref } from "@/lib/article-pagination";
import { SITE_URL } from "@/lib/metadata";

export const dynamic = "force-static";

const BASE_URL = SITE_URL;

type PublishedPost = {
  slug: string;
  updated_at?: string;
  approved_at: string;
};

export default function sitemap(): MetadataRoute.Sitemap {
  const publishedPosts: PublishedPost[] = approvedPosts;

  return [
    { url: `${BASE_URL}/` },
    ...["/categories/", "/about/", "/contact/", "/privacy/"].map((path) => ({ url: `${BASE_URL}${path}` })),
    ...Array.from({ length: Math.max(0, Math.ceil(publishedPosts.length / ARTICLES_PER_PAGE) - 1) }, (_, index) => ({
      url: new URL(articlePageHref(index + 2).split("#")[0], BASE_URL).href,
    })),
    ...categories.map((category) => ({ url: `${BASE_URL}${getCategoryHref(category.name)}` })),
    ...publishedPosts.map((post) => ({
      url: `${BASE_URL}/articles/${encodeURIComponent(post.slug)}/`,
      lastModified:
        post.updated_at || post.approved_at,
    })),
  ];
}
