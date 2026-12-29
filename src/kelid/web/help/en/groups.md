# Group encryption

One packet; up to seven recipients.

> Warning: Group encryption supports at most seven recipients per packet. It does not manage membership, revoke access to earlier messages, or synchronize groups.

## How it works

Kelid creates a random content key and protects it separately with each recipient's RSA public key. All recipients receive the same encrypted data and open the content key with their own private key.

## Hiding the recipient list

Recipient names and UUIDs are not stored in the packet. A fixed seven-slot layout uses equal-size slots, and unused slots contain random data, so the number of recipients is not revealed by that header field.

## What is still visible?

Total packet size, sending time, transport channel, IP address, and user behavior can still provide clues. If you write the recipient list in the message or file name, Kelid cannot hide it.

## Historical access

Each earlier packet remains openable with that recipient's private key. Removing a contact or changing a group does not revoke access to earlier packets.

[Back to guide](start.md)
