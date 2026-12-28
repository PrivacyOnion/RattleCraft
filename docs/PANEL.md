# Web panel

Optional. The server runs on its own; the panel is for a dedicated Linux machine (mini PC, home server)
that you want to manage from a browser: start and stop, console, players, files, settings, backups and updates.

## Install

On Debian or Ubuntu, as your normal user. Read the script first: it installs build tools and Rattle,
compiles the server, and uses `sudo` to add two services that start at boot.

```sh
curl -fsSLO https://raw.githubusercontent.com/PrivacyOnion/Rattlestone/main/panel/install.sh
less install.sh
bash install.sh
```

Then open `http://<address of the machine>:8080` and sign in with the name and password you chose.

## Update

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
