import Link from "next/link";
import ArticleListCard from "@/components/ArticleListCard";
import { approvedPosts } from "@/lib/posts";
import { ARTICLES_PER_PAGE, articlePageHref } from "@/lib/article-pagination";

export default function HomeArticleList({ pageNumber }: { pageNumber: number }) {
  const total = approvedPosts.length;
  const pageCount = Math.max(1, Math.ceil(total / ARTICLES_PER_PAGE));
  const start = (pageNumber - 1) * ARTICLES_PER_PAGE;
  const posts = approvedPosts.slice(start, start + ARTICLES_PER_PAGE);
  return <section id="articles" className="container articles" aria-labelledby="articles-title">
    <div className="section-heading"><div><h2 id="articles-title">새로 정리한 글</h2><p className="home-articles-intro">필요한 정보를 하나씩 모아갑니다.</p></div><span className="home-sort-label">최신순</span></div>
    <div className="home-article-range"><span>전체 <strong>{total}개</strong>의 글</span><span>{total ? `${start + 1}–${start + posts.length}개 표시` : "등록된 글이 없습니다."}</span></div>
    <div className="home-post-grid">{posts.map((post) => <ArticleListCard key={post.slug} post={post} />)}</div>
    {pageCount > 1 && <>
      <nav className="home-pagination" aria-label="새로 정리한 글 페이지">
        {pageNumber > 1 && <Link href={articlePageHref(pageNumber - 1)} rel="prev">← 이전</Link>}
        {Array.from({ length: pageCount }, (_, i) => i + 1).map((page) => <Link href={articlePageHref(page)} key={page} aria-label={`${page}페이지`} aria-current={page === pageNumber ? "page" : undefined}>{page}</Link>)}
        {pageNumber < pageCount && <Link href={articlePageHref(pageNumber + 1)} rel="next">다음 →</Link>}
      </nav><p className="home-page-count" aria-live="polite">{pageNumber} / {pageCount} 페이지</p>
    </>}
  </section>;
}
