-- Immutable collection material store. Apply only to an empty approved schema.
CREATE TABLE products (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 platform text NOT NULL,
 source_product_id text NOT NULL,
 UNIQUE(platform,source_product_id)
);
CREATE TABLE collection_runs (
 run_id text PRIMARY KEY,
 product_id bigint NOT NULL REFERENCES products(id),
 request_id text NOT NULL,
 attempt text NOT NULL,
 source_url text NOT NULL,
 collected_at timestamptz NOT NULL,
 status text NOT NULL CHECK(status IN ('in_progress','partial','completed','failed','needs_confirmation')),
 stop_reason text,
 manifest_path text NOT NULL,
 manifest_sha256 text NOT NULL CHECK(manifest_sha256 ~ '^[a-f0-9]{64}$'),
 payload_sha256 text NOT NULL,
 manifest jsonb NOT NULL,
 UNIQUE(product_id,run_id)
);
CREATE INDEX collection_runs_request_idx ON collection_runs(request_id);
CREATE TABLE product_observations (
 run_id text PRIMARY KEY REFERENCES collection_runs(run_id),
 product_name text NOT NULL,
 specifications jsonb NOT NULL,
 price numeric,
 currency text NOT NULL,
 price_source text NOT NULL,
 option_scope jsonb NOT NULL,
 rating_overall numeric CHECK(rating_overall BETWEEN 0 AND 5),
 rating_period numeric CHECK(rating_period BETWEEN 0 AND 5),
 rating_sample numeric CHECK(rating_sample BETWEEN 0 AND 5),
 rating_scopes jsonb NOT NULL,
 observation jsonb NOT NULL
);
CREATE TABLE review_versions (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 product_id bigint NOT NULL REFERENCES products(id),
 review_id text NOT NULL,
 content_sha256 text NOT NULL,
 body text NOT NULL,
 rating numeric CHECK(rating BETWEEN 0 AND 5),
 authored_at text,
 option_text text,
 review jsonb NOT NULL,
 UNIQUE(product_id,review_id,content_sha256)
);
CREATE TABLE collection_reviews (
 run_id text NOT NULL REFERENCES collection_runs(run_id),
 review_version_id bigint NOT NULL REFERENCES review_versions(id),
 position integer NOT NULL CHECK(position >= 0),
 PRIMARY KEY(run_id,position),
 UNIQUE(run_id,review_version_id)
);
CREATE TABLE image_assets (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 source_url text NOT NULL,
 file_path text NOT NULL,
 sha256 text NOT NULL CHECK(sha256 ~ '^[a-f0-9]{64}$'),
 format text NOT NULL,
 byte_size bigint NOT NULL CHECK(byte_size>0),
 width integer NOT NULL,
 height integer NOT NULL,
 UNIQUE(source_url,file_path,sha256)
);
CREATE TABLE collection_images (
 run_id text NOT NULL REFERENCES collection_runs(run_id),
 image_asset_id bigint NOT NULL REFERENCES image_assets(id),
 position integer NOT NULL CHECK(position >= 0),
 role text NOT NULL,
 PRIMARY KEY(run_id,position)
);
CREATE TABLE content_requests (
 request_id text PRIMARY KEY,
 input_sha256 text NOT NULL CHECK(input_sha256 ~ '^[a-f0-9]{64}$'),
 input_json jsonb NOT NULL,
 product_id bigint NOT NULL REFERENCES products(id),
 selected_run_id text,
 affiliate_url text NOT NULL,
 channel text NOT NULL CHECK(channel IN ('website','tistory')),
 visibility text NOT NULL CHECK(visibility IN ('private','public')),
 execution_mode text NOT NULL CHECK(execution_mode IN ('draft_only','publish','test_only')),
 FOREIGN KEY(product_id,selected_run_id) REFERENCES collection_runs(product_id,run_id)
);
CREATE INDEX content_requests_product_idx ON content_requests(product_id);

CREATE FUNCTION protect_immutable_material() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW IS DISTINCT FROM OLD THEN RAISE EXCEPTION 'immutable collection material'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER review_versions_immutable BEFORE UPDATE ON review_versions FOR EACH ROW EXECUTE FUNCTION protect_immutable_material();
CREATE TRIGGER collection_runs_immutable BEFORE UPDATE ON collection_runs FOR EACH ROW EXECUTE FUNCTION protect_immutable_material();
CREATE TRIGGER product_observations_immutable BEFORE UPDATE ON product_observations FOR EACH ROW EXECUTE FUNCTION protect_immutable_material();
CREATE FUNCTION protect_request_selection() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='UPDATE' THEN
  IF (to_jsonb(NEW)-'selected_run_id') IS DISTINCT FROM (to_jsonb(OLD)-'selected_run_id') THEN RAISE EXCEPTION 'immutable request input'; END IF;
  IF OLD.selected_run_id IS NOT NULL AND NEW.selected_run_id IS DISTINCT FROM OLD.selected_run_id THEN RAISE EXCEPTION 'fixed selection cannot be replaced'; END IF;
 END IF;
 IF NEW.selected_run_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM collection_runs r WHERE r.run_id=NEW.selected_run_id AND r.product_id=NEW.product_id AND r.request_id=NEW.request_id AND r.status='completed') THEN
  RAISE EXCEPTION 'selected run must be completed and belong to request/product';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER request_selection_guard BEFORE INSERT OR UPDATE ON content_requests FOR EACH ROW EXECUTE FUNCTION protect_request_selection();
CREATE FUNCTION protect_review_product() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM collection_runs r JOIN review_versions v ON v.product_id=r.product_id WHERE r.run_id=NEW.run_id AND v.id=NEW.review_version_id) THEN RAISE EXCEPTION 'review belongs to another product'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER collection_review_product_guard BEFORE INSERT OR UPDATE ON collection_reviews FOR EACH ROW EXECUTE FUNCTION protect_review_product();
