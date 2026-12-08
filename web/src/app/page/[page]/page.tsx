import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { approvedPosts } from "@/lib/posts";
import { ARTICLES_PER_PAGE } from "@/lib/article-pagination";
import { pageMetadata, SITE_NAME } from "@/lib/metadata";
import HomePage from "@/components/HomePage";
export const dynamicParams = false;
export function generateStaticParams() {
  const count = Math.max(1, Math.ceil(approvedPosts.length / ARTICLES_PER_PAGE));
  return Array.from({ length: count - 1 }, (_, i) => ({ page: String(i + 2) }));
}
function checkedPage(value: string): number {
  const count = Math.max(1, Math.ceil(approvedPosts.length / ARTICLES_PER_PAGE));
  if (!/^[1-9]\d*$/.test(value) || Number(value) < 2 || Number(value) > count) notFound();
  return Number(value);
}
export async function generateMetadata({ params }: { params: Promise<{ page: string }> }): Promise<Metadata> {
  const page = checkedPage((await params).page);
  return pageMetadata(`새로 정리한 글 ${page}페이지 | ${SITE_NAME}`, `육아용품 정보노트의 최신 글 목록 ${page}페이지입니다.`, `/page/${page}/`);
}
export default async function Page({ params }: { params: Promise<{ page: string }> }) {
  return <HomePage pageNumber={checkedPage((await params).page)} />;
}
