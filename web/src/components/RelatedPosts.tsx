"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";

type RelatedPost = { slug: string; title: string; excerpt: string; category: string; image: { src: string; alt: string } | null };
export default function RelatedPosts({ posts }: { posts: RelatedPost[] }) {
  const [page, setPage] = useState(0);
  const pageCount = Math.ceil(posts.length / 2);
  if (!posts.length) return null;
  return <div className="related-pager">
    <div className="related-horizontal-grid">
      {posts.map((post, index) => <article className="related-horizontal-card" key={post.slug} hidden={Math.floor(index / 2) !== page}>
        <Link href={`/articles/${post.slug}/`} className="related-card-image" aria-label={`${post.title} 글 보기`}>
          {post.image ? <Image src={post.image.src} alt={post.image.alt} width={320} height={360} sizes="(max-width: 620px) 108px, 155px" /> : <span className="related-image-fallback">상품 정보</span>}
        </Link>
        <div className="related-card-text"><span className="related-card-category">{post.category}</span><h3><Link href={`/articles/${post.slug}/`}>{post.title}</Link></h3><p>{post.excerpt}</p><Link className="related-card-read" href={`/articles/${post.slug}/`}>글 살펴보기 →</Link></div>
      </article>)}
    </div>
    {pageCount > 1 && <nav className="related-page-controls" aria-label="함께 살펴볼 글 페이지 이동">
      <button type="button" aria-label="이전 추천 글 페이지" disabled={page === 0} onClick={() => setPage(page - 1)}>‹</button>
      <span className="related-page-status" aria-live="polite" aria-atomic="true">{String(page + 1).padStart(2, "0")} / {String(pageCount).padStart(2, "0")}</span>
      <span className="related-page-progress" aria-hidden="true"><span style={{ width: `${((page + 1) / pageCount) * 100}%` }} /></span>
      <button type="button" aria-label="다음 추천 글 페이지" disabled={page === pageCount - 1} onClick={() => setPage(page + 1)}>›</button>
    </nav>}
  </div>;
}
