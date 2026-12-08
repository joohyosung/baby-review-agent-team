import Link from "next/link";
import { getCategory, getCategoryHref, type Post } from "@/lib/posts";

export default function PostCard({ post }: { post: Post }) {
  return (
    <article className="post-card">
      <p className="post-category"><Link href={getCategoryHref(getCategory(post))}>{getCategory(post)}</Link></p>
      <h3><Link href={`/articles/${post.slug}/`}>{post.title}</Link></h3>
      <p>{post.excerpt}</p>
      <div className="post-card-bottom">
        <time dateTime={post.display_date}>{post.display_date}</time>
        <Link href={`/articles/${post.slug}/`}>글 읽기 →</Link>
      </div>
    </article>
  );
}
