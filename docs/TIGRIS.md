# Amazing + Tigris

Amazing uses Tigris as its hosted S3-compatible object storage provider. This
means the ThinkPad does not need to stay powered on. The search index and image
metadata remain in Cloudflare D1; Tigris stores image files uploaded to Amazing.

## Free allowance

Tigris currently lists the following monthly free allowance for Standard
storage:

- 5 GB stored data.
- 10,000 Class A requests (including uploads and listings).
- 100,000 Class B requests (including downloads and HEAD requests).
- No egress fees.

The free allowance is not unlimited. Standard storage beyond the included
amount is currently listed at $0.02/GB-month, with request charges beyond the
free allowance. Review the [official pricing page](https://www.tigrisdata.com/pricing/)
before using the service; prices and quotas can change. Tigris currently says
a payment card is not required to start on its free tier.

Because the account owner must accept the provider's terms, an adult should
create and manage the Tigris account and review its billing settings.

## 1. Create the bucket and access key

1. Open [Tigris](https://www.tigrisdata.com/) and sign in with adult assistance.
2. Create a bucket named `amazing-assets` (or another globally unique name).
3. Create an S3 access key restricted to this bucket.
4. Keep the access key and secret key private. Never commit them to GitHub or
   put them in frontend JavaScript.

The S3 endpoint is `https://t3.storage.dev` and the signing region is
`auto`. Amazing uses virtual-hosted bucket addressing.

## 2. Configure the Cloudflare Worker

Set the bucket and endpoint as Worker variables:

```sh
npx wrangler secret put TIGRIS_ACCESS_KEY
npx wrangler secret put TIGRIS_SECRET_KEY
npx wrangler secret put TIGRIS_BUCKET
npx wrangler secret put TIGRIS_ENDPOINT
```

For the default endpoint, enter `https://t3.storage.dev` as the value for
`TIGRIS_ENDPOINT`. Enter the bucket name for `TIGRIS_BUCKET`. All four values
are stored as Worker secrets so credentials and bucket configuration are not
embedded in the public repository.

The endpoint and bucket can alternatively be configured as non-secret Worker
variables; credentials must always remain secrets.

## 3. Amazing storage API

- `GET /api/storage/status`: checks the bucket with a short-lived signed HEAD
  request. It never returns credentials.
- `POST /api/storage/upload`: requires a valid AtDev Accounts bearer token.
  Send the raw image bytes with an allowed image Content-Type:
  JPEG, PNG, WebP, GIF, or AVIF. Maximum size is 8 MiB. The object is stored
  under a private prefix derived from the authenticated user's subject.
- `GET /api/storage/download-url?key=...`: requires the same account and only
  issues a 15-minute download URL for objects in that user's own prefix.

Example upload:

```sh
curl -X POST \
  -H "Authorization: Bearer $ATDEV_ACCESS_TOKEN" \
  -H "Content-Type: image/webp" \
  --data-binary @image.webp \
  https://amazing.cristopheriguaran-7.workers.dev/api/storage/upload
```

The response contains an object key and a temporary download URL. Do not expose
access keys or secret keys in the browser.

## 4. Image search and rights

D1 continues to store searchable image metadata. The crawler must not copy
third-party image files merely because their URLs are public. Tigris stores
AtDev-owned uploads or images for which AtDev has permission or a suitable
licence. Existing image search results may continue to point to the original
publisher.

## 5. RustFS

RustFS remains an optional self-hosted experiment. It is no longer the default
storage provider, so Amazing does not depend on the ThinkPad or an always-on
home server.
