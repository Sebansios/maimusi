# Linux package third-party components

Python wheel components, their version metadata and included licence texts are
installed in `/usr/lib/maimusi/python/*.dist-info/`. NumPy also contains bundled
native libraries, with their licence texts in its dist-info directory. These
files remain replaceable; no frozen helper is used. System Python, GI and IBus
are provided by the operating system and governed by their own package terms.

Kiwi and kiwipiepy, including the public Kiwi model, are licensed under the
GNU Lesser General Public License version 3. The LGPL and GPL texts are in this
folder. Corresponding sources:

- https://github.com/bab2min/kiwipiepy/tree/v0.22.2
- https://pypi.org/project/kiwipiepy-model/0.22.1/#files

The spacing model `spacing.hctg` and its sources are described in
THIRD_PARTY_NOTICES.md.

Ed25519 verification uses the distribution-provided python3-cryptography
package, under its distributor's applicable license terms. Fontconfig is also
provided by the distribution. Optional full Noto CJK fonts are distributed under
SIL Open Font License 1.1; their existing build manifest records the source,
license, byte count and SHA-256. No font binary is included in this source tree.
The font license is available in the package license directory when a font
manifest is supplied at build time.
