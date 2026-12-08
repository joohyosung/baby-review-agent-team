import type { Metadata } from "next";
import { pageMetadata, SITE_URL, SITE_NAME } from "@/lib/metadata";
import JsonLd from "@/components/JsonLd";
import Link from "next/link";
import { notFound } from "next/navigation";
import { approvedPosts, getCategory, getCategoryHref, getRelatedPosts } from "@/lib/posts";
import SiteHeader from "@/components/SiteHeader";
import SiteFooter from "@/components/SiteFooter";
import RelatedPosts from "@/components/RelatedPosts";
import CoupangBanner from "@/components/CoupangBanner";
import AffiliatePurchaseLink from "@/components/AffiliatePurchaseLink";
import ArticleMarkdown from "@/components/ArticleMarkdown";

export const dynamicParams = false;

export function generateStaticParams() {
  return approvedPosts.map((post) => ({ slug: post.slug }));
}

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const post = approvedPosts.find((item) => item.slug === slug);
  if (!post) notFound();
  return pageMetadata(post.title, post.excerpt, `/articles/${post.slug}/`, {
    publishedTime: post.approved_at,
    modifiedTime: (post as { updated_at?: string }).updated_at || post.approved_at,
  });
}

export default async function ArticlePage({ params }: Props) {
  const { slug } = await params;
  const post = approvedPosts.find((item) => item.slug === slug);
  if (!post) notFound();

  const url = `${SITE_URL}/articles/${post.slug}/`;
  const structuredData = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "BlogPosting", "@id": `${url}#article`,
        headline: post.title, description: post.excerpt, url,
        mainEntityOfPage: { "@type": "WebPage", "@id": url },
        datePublished: post.approved_at,
        dateModified: (post as { updated_at?: string }).updated_at || post.approved_at,
        articleSection: getCategory(post), inLanguage: "ko-KR",
        publisher: { "@type": "Organization", name: SITE_NAME, url: `${SITE_URL}/about/` },
      },
      {
        "@type": "BreadcrumbList",
        itemListElement: [
          { "@type": "ListItem", position: 1, name: "홈", item: `${SITE_URL}/` },
          { "@type": "ListItem", position: 2, name: getCategory(post), item: `${SITE_URL}${getCategoryHref(getCategory(post))}` },
          { "@type": "ListItem", position: 3, name: post.title, item: url },
        ],
      },
    ],
  };
  const relatedPosts = getRelatedPosts(post);
  const affiliate = (post as {
    affiliate?: { url: string; product_name: string; provider?: string };
  }).affiliate;
  const isNaver = affiliate?.provider === "naver_shopping_connect";
  const productImages = (post as {
    product_images?: { src: string; alt: string }[];
  }).product_images || [];

  return (
    <>
      <a className="skip-link" href="#article">본문으로 이동</a>
      <SiteHeader />
      <JsonLd data={structuredData} />

      <main id="article" className="article-container">
        <nav className="breadcrumbs" aria-label="현재 위치">
          <Link href="/">홈</Link><span aria-hidden="true">/</span>
          <Link href={getCategoryHref(getCategory(post))}>{getCategory(post)}</Link>
          <span aria-hidden="true">/</span><span aria-current="page">현재 글</span>
        </nav>
        <article>
          <header className="article-heading">
            <p className="post-category"><Link href={getCategoryHref(getCategory(post))}>{getCategory(post)} 모아보기 →</Link></p>
            <h1>{post.title}</h1>
            <time dateTime={post.display_date}>{post.display_date}</time>
          </header>
          <p className="affiliate-notice" role="note">{isNaver
            ? "이 포스팅은 네이버 쇼핑 커넥트 활동의 일환으로, 판매 발생 시 수수료를 제공받습니다."
            : "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."}</p>
          <div className="article-body">
            <ArticleMarkdown productInfoContract={(post as { product_info_contract?: string }).product_info_contract} content={post.content_markdown} productImages={productImages} basicInfoLabels={(post as { product_info_basic_labels?: string[] }).product_info_basic_labels} purchaseLink={affiliate ? (
              <div className="affiliate-purchase">
                <AffiliatePurchaseLink
                  href={affiliate.url}
                  provider={affiliate.provider}
                  productName={affiliate.product_name}
                  productId={String(post.product_id)}
                  articleSlug={post.slug}
                />
              </div>
            ) : null} />
          </div>
        </article>
        {relatedPosts.length > 0 && (
          <section className="related-posts" aria-labelledby="related-title">
            <div className="section-heading"><h2 id="related-title">함께 살펴볼 글</h2><Link className="text-link" href={getCategoryHref(getCategory(post))}>같은 카테고리 보기 →</Link></div>
            <RelatedPosts posts={relatedPosts.map((related) => ({ slug: related.slug, title: related.title, excerpt: related.excerpt, category: getCategory(related), image: (related as { product_images?: { src: string; alt: string }[] }).product_images?.[0] ?? null }))} />
          </section>
        )}
        <CoupangBanner />
        <div className="article-bottom">
          <Link href="/#articles">다른 글 살펴보기 →</Link>
        </div>
      </main>

      <SiteFooter />
    </>
  );
}
