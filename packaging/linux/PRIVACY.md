# Linux privacy and network use

Maimusi processes input locally. Settings, registered words and remembered
spacing are stored in the user's configuration. When a sync folder is selected,
wordbook files are read and written in its Maimusi subdirectory; the folder's
own synchronization provider may receive them. Maimusi does not send these
files to Sebansios.

When enabled, an update check requests a signed manifest from
`dl.sebansios.com`. A user-requested package download and, when enabled, a font
download also contact that server. These requests do not include typed text or a
device identifier; ordinary connection metadata such as the IP address reaches
the server. Update packages are checked against the signed size and SHA-256.
Downloading a package does not install it. Font files are checked against the
packaged manifest and are subject to the SIL Open Font License 1.1.
