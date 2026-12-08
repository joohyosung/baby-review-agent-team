import type { Metadata } from "next";
import { pageMetadata, SITE_URL } from "@/lib/metadata";
import JsonLd from "@/components/JsonLd";
import Link from "next/link";
import { notFound } from "next/navigation";
import PageShell from "@/components/PageShell";
import ArticleListCard from "@/components/ArticleListCard";
import { approvedPosts, categories, getCategory } from "@/lib/posts";

export const dynamicParams = false;
export function generateStaticParams() { return categories.map(({ slug }) => ({ category: slug })); }
type Props = { params: Promise<{ category: string }> };
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { category } = await params;
  const item = categories.find((item) => item.slug === category);
  if (!item) notFound();
  return pageMetadata(`${item.name} | 육아용품 정보노트`, item.description, `/categories/${item.slug}/`);
}
export default async function CategoryPage({ params }: Props) {
  const { category } = await params;
  const item = categories.find((item) => item.slug === category);
  if (!item) notFound();
  const posts = approvedPosts.filter((post) => getCategory(post) === item.name);
  return (
    <PageShell>
      <JsonLd data={{
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "홈", item: `${SITE_URL}/` },
          { "@type": "ListItem", position: 2, name: "카테고리별 모아보기", item: `${SITE_URL}/categories/` },
          { "@type": "ListItem", position: 3, name: item.name, item: `${SITE_URL}/categories/${item.slug}/` },
        ],
      }} />
      <Link className="back-link" href="/categories/">← 모든 카테고리</Link>
      <h1>{item.name}</h1><p className="page-intro">{item.description}</p>
      <h2 className="listing-heading">살펴볼 글 <span>{posts.length}개</span></h2>
      <div className="home-post-grid">{posts.map((post) => <ArticleListCard key={post.slug} post={post} />)}</div>
    </PageShell>
  );
}
