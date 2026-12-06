# Amazing + Cloudinary

Amazing uses Cloudinary to host and deliver public AtDev images. The integration
uses Cloudinary unsigned upload presets, so it does not require API secrets,
private keys, or Worker secrets.

## What this integration does

- Uploads public images directly from the browser to Cloudinary.
- Uses Cloudinary's CDN to deliver uploaded images.
- Keeps search pages and image metadata in Cloudflare D1.
- Does not copy third-party images from search results without permission.

Unsigned uploads are intentionally public: anyone who discovers the preset name
can attempt uploads. Use a dedicated preset for Amazing, keep its settings
restricted, and upload only public, non-sensitive images. Do not use this
feature for private files, identity documents, or personal photos.

## One-time setup

An adult should create/manage the Cloudinary account and review its plan,
usage limits, and billing settings.

1. Open [Cloudinary](https://cloudinary.com/) and create a product environment.
2. In **Settings → Upload → Upload presets**, create a preset named
   `amazing_public` (or another unique name).
3. Set **Signing Mode** to **Unsigned**.
4. Restrict allowed formats to `jpg,png,webp,gif,avif`.
5. Set a fixed folder such as `atdev/amazing`.
6. Disable overwriting and user-supplied public IDs; use unique filenames.
7. Save the preset.

The preset name is public configuration, not a password. It must not be treated
as authentication or authorization. The frontend applies an 8 MiB convenience
limit, but unsigned presets do not enforce a reliable per-preset file-size cap.
Do not publish this upload control broadly if usage abuse would be a problem.

## Configure Amazing

Copy the **Cloud name** from the Cloudinary dashboard and set these two public
Worker variables in `wrangler.jsonc`:

- `CLOUDINARY_CLOUD_NAME`
- `CLOUDINARY_UPLOAD_PRESET`

These are public values. They are not secrets and must never contain an API
secret or private key. No `wrangler secret put` commands are required.

After setting the values, deploy Amazing. The app reads the public settings
from `/api/config` and checks them at `/api/storage/status`.

## Upload behavior

The upload control appears in Amazing's Images mode after Cloudinary is
configured. It requires the user to sign in to AtDev Accounts as a user
experience check, then uploads directly to Cloudinary using the unsigned
preset. This browser-side sign-in check is not a security boundary: the preset
itself is public.

Successful uploads return a Cloudinary HTTPS delivery URL. Uploads are public
and are not automatically inserted into Amazing's search index.

## API

- `GET /api/storage/status`: reports whether the Cloudinary public settings
  are present. It does not expose credentials because there are none.
- `GET /api/config`: returns the public Cloudinary cloud name and preset.

## Image rights

Only upload images AtDev owns or has permission to publish. Search results
continue to link to the original publishers. A public URL does not mean an
image is free to copy or rehost.
