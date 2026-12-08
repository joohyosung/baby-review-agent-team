import { GoogleAnalytics } from "@next/third-parties/google";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://baby-product-review-blog.web.app"),
  verification: {
    google: "FnP9_4aT3n3xF0i2-H7dCiriKYcSqDC5C16gBpE96hQ",
    other: { "naver-site-verification": "39deb889b7944dd4e9f11bddbfafbbae1d5b46c1" },
  },
  title: "육아용품 정보노트",
  description: "육아용품의 기본 정보와 구매 전에 확인할 내용을 정리합니다.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ko">
      <head>
        <script
          async
          src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-2126502022794228"
          crossOrigin="anonymous"
        />
      </head>
      <body>{children}</body>
      <GoogleAnalytics gaId="G-NT2D39WLNY" />
    </html>
  );
}
