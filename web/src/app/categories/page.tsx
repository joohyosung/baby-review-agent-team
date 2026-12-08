import type { Metadata } from "next";
import { pageMetadata } from "@/lib/metadata";
import Link from "next/link";
import PageShell from "@/components/PageShell";
import { categories, getCategoryHref } from "@/lib/posts";

export const metadata: Metadata = pageMetadata("카테고리별 모아보기 | 육아용품 정보노트", "먹거리·간식, 수유·이유용품, 외출·이동용품 등 관심 있는 상품의 정보와 사용평을 찾아보세요.", "/categories/");

export default function CategoriesPage() {
  return (
    <PageShell>
      <p className="eyebrow">필요한 용품 찾아보기</p>
      <h1>카테고리별 모아보기</h1>
      <p className="page-intro">관심 있는 용품부터 상품 정보와 사용평을 살펴보세요.</p>
      <div className="category-grid">
        {categories.map((category) => (
          <Link className="topic-card category-card" href={getCategoryHref(category.name)} key={category.slug}>
            <span className="topic-number">글 {category.count}개</span>
            <h2>{category.name}</h2><p>{category.description}</p>
            <span className="category-more">모아보기 →</span>
          </Link>
        ))}
      </div>
    </PageShell>
  );
}
