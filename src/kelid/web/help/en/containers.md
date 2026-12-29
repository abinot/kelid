# .kelid format and notes

The original file name and path are encrypted. The packet's own size, type, version, creation time and public note are visible before decryption.

> Warning: The public note is deliberately readable before decryption. Never put sensitive data, real names, or file paths in it.

## What is encrypted?

File names, extensions, folder paths, MIME types, sizes, timestamps, hashes, attachments, message text, private notes, and descriptions inside the packet are not readable after encryption.

## Adding files and text

- **Attachments:** files such as a README are encrypted inside the packet together with the main data.
- **Private notes:** stored in the encrypted inner data and visible only after decryption.
- **Public note:** remains in the outer header and is readable by anyone holding the packet.

## Output name

The default packet name is `file.kelid`. Anyone can see a name you choose for the packet. The original file name is restored after decryption.

## Short text and binary packets

Short messages use a Persian marker with a body encoded in Persian (spaces between every Persian symbol), Base58, or Base64. Encoding only improves display and copying; encryption already happened before encoding. You can save encoded text as `txt`, `md`, `html`, or `pdf`, or save the raw binary packet as `.kelid`.

Files of any size and format are always saved as raw binary `.kelid` packets and are never text-encoded, because text encoding greatly increases file size. Decryption accepts all three text encodings and the legacy English marker.

## Size and traffic patterns

Payloads larger than 70 MiB use independently authenticated chunks in format version 2; version 1 remains readable. The format limit is 4 GiB. Packet size and transfer time can still leak approximate information. The normal packet creation request limit is 600 MiB.

## Large file

In the Qt app or desktop Chromium, select one file without a note and choose **Chunk and encrypt a large file**. Each part holds up to 69 MiB of input data and at most 70 MiB of output. Keep all parts and `manifest.kelid` together.

To restore, open the large-file folder in the decryption page, enter the password if needed, verify the details and signature fingerprint, and choose a destination outside the parts folder. Wait for read-back verification.

[Back to guide](start.md)
