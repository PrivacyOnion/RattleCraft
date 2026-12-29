# Web panel

Optional. The server can run on its own. The panel is for a Windows PC or a dedicated Linux machine
that you want to manage from a browser: start and stop, console, players, files, settings, backups and updates.

## Using the panel

The English dashboard contains seven views. Choose **Overview** to copy the server address, check player counts and resource usage, or send a command. The charts show up to 60 readings collected in the current tab. CPU usage is relative to one core. The sun or moon button changes the theme locally.

- **Console** shows the last 2,000 events with local timestamps. Filter by text and use the arrow keys to recall commands. Player chat and plugin messages keep their original language.
- **Players** lists connected users and lets you grant or revoke operator rights after confirmation. The panel asks the private server console for names at most once every five seconds. Portraits are generated locally from usernames.
- **Files** supports drag and drop, downloads, search, sorting and text editing. Press Ctrl+S or Command+S to save a file.
- **Backups** archives the world. Stop the server before restoring a backup. A forced stop can lose recent changes.
- **Settings** changes only the properties you edit. Restart the server to apply them.
- **Update** builds the latest source in a Linux checkout. Other installations show manual update instructions.

## Local Windows setup

Install Python 3.11 or newer and make sure the `python` command works. For a source checkout, copy the files `panel.py`, `page.html` and `start-panel.bat` from `panel/` to a separate, writable folder. Put the Windows build in `server/rattlestone.exe` under that folder. The Windows panel archive already has this layout.

Run `start-panel.bat`, choose your credentials on first use and open <http://127.0.0.1:8080>. Keep the launcher open. Use the panel to stop the server before closing it. The launcher binds the panel to loopback. The game uses its own `server-ip` and `server-port` settings.

To upgrade, stop both processes and back up the entire installation folder. Replace the binary and the three panel files. Keep `server/save/`, `server/server.properties`, `backups/` and `panel.json`.

## Install on Linux

On Debian or Ubuntu, as your normal user. Read the script first: it installs build tools and Rattle,
compiles the server, and uses `sudo` to add two services that start at boot.

```sh
curl -fsSLO https://raw.githubusercontent.com/PrivacyOnion/Rattlestone/main/panel/install.sh
less install.sh
bash install.sh
```

Then open `http://<address of the machine>:8080` and sign in with the name and password you chose.

## Update on Linux

```sh
bash ~/rattlestone/source/panel/update.sh
```

The world, settings and login are kept.

## Security

Whoever signs in to the panel controls the server and its files.

- It speaks plain HTTP, so the password crosses the network unencrypted. Keep it on your home network.
- Do not forward port `8080` on your router. To reach it from outside, use a VPN or an SSH tunnel:
  `ssh -L 8080:localhost:8080 you@machine`, then open `http://localhost:8080`.
- The password is stored salted and hashed, and sign-in is limited to five tries a minute.
