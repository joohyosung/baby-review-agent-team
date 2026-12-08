import type { Metadata } from "next";

export const SITE_URL = "https://baby-product-review-blog.web.app";
export const SITE_NAME = "육아용품 정보노트";
export const SITE_DESCRIPTION = "육아용품의 주요 기능과 특징, 구매자 후기에서 나타난 장단점을 정리합니다. 제품별 차이와 구매 전 확인할 사항을 살펴보고, 우리 아이에게 필요한 용품을 선택하는 데 참고하세요.";

export function pageMetadata(title: string, description: string, path: string,
  dates?: { publishedTime: string; modifiedTime: string }): Metadata {
  return {
    title, description,
    alternates: { canonical: path },
    openGraph: {
      title, description, url: `${SITE_URL}${path}`, siteName: SITE_NAME, locale: "ko_KR",
      ...(dates ? { type: "article" as const, ...dates } : { type: "website" as const }),
    },
    twitter: { card: "summary", title, description },
  };
}
