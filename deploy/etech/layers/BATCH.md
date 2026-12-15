# Verified batch intake

The Python module verifies a publisher's OpenPGP detached signature over one release manifest using gpgv. It accepts no signing keys from the release directory. The administrator provisions publisher.gpg independently, with only currently trusted public keys. No private key is needed on the deployment host. When removing a publisher, replace the keyring before applying a release.

The releases directory contains release.json, release.sig and one or more .patch files. A missing or empty directory contributes no patches. Publish complete releases together. The manifest is an ordered JSON object keyed by the lowercase SHA-256 digest of each patch. Each record has file, version and files. The files map uses relative target names and base and result SHA-256 values. The deployment layer must check permitted targets and exact input and output fingerprints before mounting any file.

Call verified_inputs(root, version, excluded) to obtain the enabled patches as verified bytes and metadata. Pass the profile's exclude list as excluded. Never reread patch files after verification. The module never executes patch contents. An unsigned or incomplete release fails validation. Replacing a file alone does not update the running service.

Run python3 -B test_batch.py -v from this directory. Integration tests use a temporary test identity and require gpg, gpgconf and gpgv.

The portable loader in patch_loader.py merges the signed inventory into the default profile. Validate with read_config(profile_path) followed by build_patches(config["patches"]). This produces verified bytes by target path, without starting a web server or writing to the base image. The default source uses the pinned OpenProject image and requires Docker. Site-specific Compose definitions, account integration, keys and local deployment adapter are not distributed here.
