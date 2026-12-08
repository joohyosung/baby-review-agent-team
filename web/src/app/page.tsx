import type { Metadata } from "next";
import { pageMetadata, SITE_NAME, SITE_DESCRIPTION } from "@/lib/metadata";
import HomePage from "@/components/HomePage";
export const metadata: Metadata = pageMetadata(`${SITE_NAME} | 상품 정보·후기·구매 가이드`, SITE_DESCRIPTION, "/");
export default function Home() { return <HomePage pageNumber={1} />; }
