# Abinot Kelid User Guide

Use a short message to try account creation, encryption, decryption, and backups on your own device.

## Create an account and sign in

On the sign-in screen, select **Create new account**. Choose a reminder word, read the naming guide, and enter your passphrase twice. In the final step, select **Generate keys and create account**. If you already have an account, choose its name from the list and unlock it with your passphrase.

On mobile, open the menu with the three-line button at the top of the page. The language button switches between Persian and English. Use `Tab` to move between controls and `Enter` to choose an option.

## Encrypt and open your first message

1. Open **Secure message**, choose password mode, and write a test message. Choose a separate password for the packet and repeat it.
2. Choose a text encoding mode: **Persian** (default), **Base58**, or **Base64**. The Persian mode inserts spaces between every Persian symbol for readability. This encoding is not encryption; encryption always happens first.
3. Encrypt your message. **Copy message** includes both markers, starting with `-----آغاز نوشته های رمزنگاری شده | سامانه کلید ابینوت -----`.
4. Choose `.txt`, `.md`, `.html` or `.pdf` for the encoded message or `.kelid` for the raw binary packet. If your PDF viewer reorders letters when copying, open the exported PDF directly in Kelid.
5. Select **Open this packet** to test your own message. To open a message from elsewhere, paste the encrypted text or choose the saved file in **Decrypt and inspect**, enter the packet password, and select **Decrypt and restore content**.

## Files and binary packets

For every file, of any size and format, the output is always a raw binary `.kelid` packet. Encrypted files are never text-encoded because text encoding greatly increases their size. The real file name, extension, media type, and size stay inside the encrypted packet and are restored after decryption.

## Core tools

Choose **Text and hashes** in the sidebar. You can use all these tools directly:

- **Text encoder:** encode and decode short text with Persian, Base58, or Base64.
- **SHA-256 fingerprint:** hash a file or text for comparison.
- **Text statistics:** count characters, words, lines, and UTF-8 size.
- **File inspector:** show the size, SHA-256 hash, and outer metadata of a `.kelid` file.

Persian, Base58, and Base64 only change the display; they do not replace encryption.

## Personal plugins

You can build and install local cleanup plugins from the available steps: trim surrounding whitespace, normalize line endings, convert Persian digits, and normalize Persian letters. The text encoder, hash, and text statistics are core tools now, not plugins.

## Back up and lock the account

Open **Backup and transfer** and create a full account backup with a separate backup password. Keep the `.kelid` file somewhere you can reach if the device is lost. Restoring requires both the file and its password.

After you finish, select **Lock account**. Closing the tab alone does not lock the account in the local service.

## Shortcuts and guides

After signing in, press `Ctrl+K` (`⌘K` on Mac), enter the section name and press `Enter` to open the first result.

- [Reminder names](reminder.md)
- [Choosing a password](password.md)
- [Groups and recipients](groups.md)
- [Identity and keysets](identity.md)
- [Signatures and authenticity](signatures.md)
- [Backup and transfer](backup.md)
- [.kelid format and notes](containers.md)
- [Privacy and limits](privacy.md)
