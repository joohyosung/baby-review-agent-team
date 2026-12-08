import Image from "next/image";
import Link from "next/link";
import { getCategoryHref, type Post } from "@/lib/posts";

export default function ArticleListCard({ post }: { post: Post }) {
      const href = `/articles/${post.slug}/`;
      const image = post.product_images?.[0];
  return <article className={`home-post-card${image ? "" : " without-image"}`}>
        {image && <Link href={href} className="home-post-thumb" aria-label={`${post.title} 글 읽기`}><Image src={image.src} alt={image.alt} fill sizes="(max-width: 620px) 96px, 128px" /></Link>}
        <div className="home-post-copy"><Link className="home-post-category" href={getCategoryHref(post.category)}>{post.category}</Link>
          <h3><Link href={href} title={post.title}>{post.title}</Link></h3><p className="home-post-excerpt">{post.excerpt}</p>
          <div className="home-post-meta"><time dateTime={post.display_date}>{post.display_date}</time><Link href={href}>글 읽기 <span aria-hidden="true">↗</span></Link></div>
        </div>
      </article>;
}
