# RattleCraft (ex AURA-Rattle v2) — problèmes candidats pour issues GitHub (rattle-foundation/rattle)

> **NE RIEN POSTER.** Ce fichier est une liste de candidats préparée à partir de
> `REPORT.md`, `REPORT-w1.md` … `REPORT-w4.md`, `BENCH-CLEAN.md` et des sondes de
> `probes/` (expérience du 24 décembre 2026 : portage de modules d'AURA, serveur
> Minecraft 1.8.9, en Rattle Foundation). Chaque issue ci-dessous est prête à
> relire, amender ou écarter avant tout dépôt sur GitHub.
>
> **Version concernée pour toutes les issues : `v0.1.0-preview.2`**
> (release « Preview 2 » du 23 décembre 2026, commit `af85f4ed9041` d'après
> `cargo-rattle --version` ; plateforme testée : Linux x86_64).
>
> Gravités : **bloquant** = empêche un serveur AURA entier (ou sa preuve
> complète) ; **gênant** = contournement possible mais coûteux/fragile ;
> **mineur** = friction de portage ou manque ponctuel.
> Types : **bug**, **manque std**, **demande de fonctionnalité**.
> Tri : gravité décroissante.

## Sommaire

| # | Titre d'issue (EN) | Gravité | Type |
|---|---|---|---|
| 1 | `prove` cannot close the `Condvar::wait` precondition (`guard.debt.is_owed`) with the default tactic | bloquant | bug (preuve) |
| 2 | `std::panic::catch_unwind` does not catch panics: the process aborts with SIGILL | bloquant | bug |
| 3 | `std::sync::mpsc` channels are missing from the standard library | bloquant | manque std |
| 4 | No package index / external crates: no serde, flate2, tokio equivalents available | bloquant | demande de fonctionnalité |
| 5 | No zlib/deflate compression available (std or ecosystem) for network protocols | bloquant | manque std / demande de fonctionnalité |
| 6 | `extern "C"` FFI cannot be built with the standard tool (`--image` required, multi-step pipeline) | gênant | demande de fonctionnalité |
| 7 | Linking FFI against a shared-library image segfaults (only an executable image works) | gênant | bug |
| 8 | `Condvar::wait_timeout` is missing | gênant | manque std |
| 9 | `Box<dyn Trait>` fails with `lost-value` in pure Rattle (only works in `#![dialect(Rust)]`) | gênant | bug / manque std |
| 10 | `async fn` compiles but there is no async runtime / `block_on` | gênant | demande de fonctionnalité |
| 11 | All IO functions must be `#[unconfined]`: no contract can cover IO | gênant | demande de fonctionnalité |
| 12 | Default proof tactic cannot handle float noise code (NaN, float→int) or negative `i32 as u32` casts | gênant | demande de fonctionnalité (preuve) |
| 13 | `cargo-rattle prove` takes tens of seconds and lots of RAM on small modules | gênant | bug (performance outil) |
| 14 | Proved binaries run ~33–37 % slower than Rust `-O` (release builds are on par) | gênant | bug (performance) |
| 15 | TCP read timeout is reported as `ErrorKind::WouldBlock` instead of `TimedOut` | gênant | bug |
| 16 | `std::env::set_var` is missing | mineur | manque std |
| 17 | `Box<dyn Error>` has no `From<&str>` | mineur | manque std |
| 18 | Plain structs need `#[derive(Drop)]` in pure Rattle, otherwise `lost-value` | mineur | manque std / documentation |
| 19 | `Mutex::lock` / `RwLock` / `JoinHandle::join` return values directly instead of `Result` (Rust porting friction) | mineur | demande de fonctionnalité / documentation |
| 20 | Proof of `usize` arithmetic needs explicit size bounds or `#![targets("x86_64-linux")]` (usize may be 32-bit) | mineur | documentation / demande de fonctionnalité |
| 21 | Proofs only on Linux x86-64; no compiler download for macOS, Windows builds without proofs | mineur | demande de fonctionnalité |

---

## Bloquants

### 1. `prove` cannot close the `Condvar::wait` precondition (`guard.debt.is_owed`) with the default tactic

- **Gravité :** bloquant
- **Type :** bug (preuve) — ou, si c'est attendu, manque de tactique/exemple documenté
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de sonde minimale dans les rapports : le cas réel est la
file de log `Mutex` + `Condvar` du squelette de serveur `aura-rattle/`
(412 lignes, un thread par client, file inter-threads en `Mutex<VecDeque>` +
`Condvar` faute de `mpsc`, voir issue 3). Après marquage `#[unconfined]` des
fonctions IO et correction des casts/débordements, `cargo-rattle prove` ne
bloque plus que sur **un seul but** :

```
goal wait-q-requires : guard.debt.is_owed ≡ false
```

C'est la précondition de `Condvar::wait` (ordre de verrouillage / « debt » du
`MutexGuard`). Les 11 autres fonctions du serveur, dont le contrat
`varint_len`, passent.

**Attendu vs obtenu.** Attendu : la tactique par défaut (`auto` /
`proofs/Lib.antt` inchangée) ferme la précondition d'un usage canonique
`Mutex` + `Condvar`, ou l'outil indique la preuve AnTT manuelle attendue.
Obtenu : but ouvert, serveur entier non prouvé ; le binaire livré est le build
non prouvé (l'outil le dit honnêtement).

**Contournement dans AURA.** Aucun contournement prouvé : soit écrire une
preuve AnTT manuelle du Condvar, soit restructurer la file vers un modèle
prouvable — les deux restent à faire. C'est le point précis qui empêche
« serveur entier prouvé ».

### 2. `std::panic::catch_unwind` does not catch panics: the process aborts with SIGILL

- **Gravité :** bloquant
- **Type :** bug
- **Version :** v0.1.0-preview.2

**Repro minimal** (sonde `panic_catch` de w2) :

```rust
#[unconfined]
fn main() {
    println!("avant panic");
    let r = std::panic::catch_unwind(|| { panic!("boom-test"); });
    println!("catch_unwind_is_err={}", r.is_err());
    println!("PANIC_CATCH_OK");
}
```

**Attendu vs obtenu.** Attendu (sémantique Rust) : `catch_unwind` rend `Err`,
le programme continue. Obtenu : le panic avorte le processus par instruction
illégale (**SIGILL, exit 132**) ; `catch_unwind` ne rattrape rien. Conséquence
serveur : un panic dans un thread client tue tout le serveur.

**Contournement dans AURA.** Discipline anti-panic totale dans le squelette :
aucun `unwrap`/`expect`/indexation directe, toute erreur ferme la connexion.
À tenir sur des milliers de lignes, sans filet ; l'alternative serait
l'isolation par processus. Si `panic = abort` est un choix de conception
assumé, l'issue devient : retirer/documenter `catch_unwind` et documenter
l'isolation recommandée pour les serveurs.

### 3. `std::sync::mpsc` channels are missing from the standard library

- **Gravité :** bloquant
- **Type :** manque std
- **Version :** v0.1.0-preview.2

**Repro minimal** (sonde `probes/mpsc.rt`, identique dans w2) :

```rust
#[unconfined]
fn main() {
    let (tx, rx) = std::sync::mpsc::channel::<i32>();
    std::thread::spawn(move || { tx.send(42).unwrap(); });
    println!("channel={}", rx.recv().unwrap());
}
```

**Attendu vs obtenu.** Attendu : canal mpsc comme en Rust. Obtenu : erreur de
compilation `nothing named mpsc is in scope` — absent de cette std.

**Contournement dans AURA.** Toutes les files inter-threads réécrites en
`Arc<Mutex<VecDeque>>` + `Condvar`. Effet de bord majeur : c'est précisément
ce Condvar qui bloque la preuve complète du serveur (issue 1), et
`wait_timeout` manque aussi (issue 8).

### 4. No package index / external crates: no serde, flate2, tokio equivalents available

- **Gravité :** bloquant
- **Type :** demande de fonctionnalité
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de code : le README indique qu'il n'y a pas d'index de
packages ; `add` prend une URL + checksum ou un dossier local. Il n'existe
donc pas d'équivalent prêt à l'emploi de serde (JSON), flate2 (zlib), tokio
(async), ni de quoi charger des plugins.

**Attendu vs obtenu.** Attendu (pour porter un serveur Rust existant) : un
index ou au minimum quelques crates officielles de base. Obtenu : zéro
dépendance disponible ; tout ce qui vient de crates en Rust doit être réécrit
ou adapté à la main.

**Contournement dans AURA.** JSON du statut Minecraft écrit à la main dans le
squelette ; NBT et compression à écrire aussi (voir issue 5) ; pas de
plugins. Le coût de migration est dans les bibliothèques absentes, pas dans
le langage.

### 5. No zlib/deflate compression available (std or ecosystem) for network protocols

- **Gravité :** bloquant
- **Type :** manque std / demande de fonctionnalité
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de sonde dédiée : rien dans la std testée ne fournit
zlib/deflate, et aucune crate ne le fournit non plus (issue 4). Le protocole
Minecraft 1.8.9 compresse les chunks en zlib dès que la compression est
négociée.

**Attendu vs obtenu.** Attendu : un moyen supporté de compresser/décompresser
en zlib (std, crate officielle, ou FFI simple vers la libz système).
Obtenu : rien ; la seule voie FFI est le pipeline `--image` maison (issue 6),
hors preuve.

**Contournement dans AURA.** Squelette livré **sans compression** : 25 chunks
plats = 1 235 584 octets envoyés bruts (~300 ms côté client de test). Pour un
vrai serveur, il faudrait écrire la compression à la main.

---

## Gênants

### 6. `extern "C"` FFI cannot be built with the standard tool (`--image` required, multi-step pipeline)

- **Gravité :** gênant
- **Type :** demande de fonctionnalité
- **Version :** v0.1.0-preview.2

**Repro minimal** (sonde `probes/ffi.rt`, variante w2 avec
`puts`/`strlen`/`abs`/`getpid`/`clock`) :

```rust
use std::ffi::CString;
use std::os::raw::{c_char, c_int};
unsafe extern "C" { fn puts(s: *const c_char) -> c_int; }
#[unconfined]
fn main() {
    let msg = CString::new("ffi puts depuis Rattle").unwrap();
    let rc = unsafe { puts(msg.as_ptr()) };
    println!("puts rc={}", rc);
}
```

**Attendu vs obtenu.** Attendu : `cargo-rattle build` (ou `build.sh`) lie le
code étranger, ou documente la commande unique pour le faire. Obtenu :
`error: the program calls foreign code through puts, so it needs an --image`,
et `build` ne prend pas `--image` (`only link and verdict take an --image`).
La voie qui marche est un pipeline manuel en 5 étapes
(`rattle bodies` → `rattle object` → `rattle imports` → `cc` sur l'objet
d'imports → `rattle link --unproved --image …`), hors de toute preuve
(axiomes à déclarer pour le mode prouvé). À noter aussi : la déclaration doit
être `unsafe extern "C"`, pas `extern "C"`.

**Contournement dans AURA.** Pipeline maison de w2 (`build-ffi.sh`), vérifié
fonctionnel (`puts_rc=26 strlen=25 abs=42 ptr_x=42 FFI_OK`, binaire
214 304 o). Pas de raccourci vers zlib/libc depuis l'outil standard.

### 7. Linking FFI against a shared-library image segfaults (only an executable image works)

- **Gravité :** gênant
- **Type :** bug
- **Version :** v0.1.0-preview.2

**Repro minimal.** Même sonde FFI que l'issue 6, en suivant le pipeline
`--image` de w2, mais en produisant l'image en bibliothèque partagée (`.so`)
au lieu d'un exécutable : le programme résultant segfault (**rc=139**, testé).
Avec une image exécutable (`cc -o image-exe imports.o -lpthread`), le même
programme tourne.

**Attendu vs obtenu.** Attendu : soit l'image `.so` fonctionne, soit l'outil
refuse explicitement ce mode avec un message clair. Obtenu : segfault à
l'exécution, sans diagnostic.

**Contournement dans AURA.** Toujours produire l'image en exécutable
(`image-exe`), jamais en `.so`.

### 8. `Condvar::wait_timeout` is missing

- **Gravité :** gênant
- **Type :** manque std
- **Version :** v0.1.0-preview.2

**Repro minimal** (sonde `condvar_wait_timeout` de w2) :

```rust
use std::sync::{Mutex, Condvar};
use std::time::Duration;
#[unconfined]
fn main() {
    let pair = (Mutex::new(false), Condvar::new());
    let guard = pair.0.lock();
    let r = pair.1.wait_timeout(guard, Duration::from_millis(10));
    println!("timed_out={}", r.1.timed_out());
}
```

**Attendu vs obtenu.** Attendu : `wait_timeout` comme en Rust (`wait` et
`notify_one` existent et marchent). Obtenu : erreur de compilation
`` `Condvar` has no method `wait_timeout` ``.

**Contournement dans AURA.** Files `Mutex` + `Condvar` sans timeout :
polling ou thread dédié pour tout ce qui doit se réveiller périodiquement
(tick, flush de log, keepalive).

### 9. `Box<dyn Trait>` fails with `lost-value` in pure Rattle (only works in `#![dialect(Rust)]`)

- **Gravité :** gênant
- **Type :** bug / manque std
- **Version :** v0.1.0-preview.2

**Repro minimal.** La sonde `probes/dialect.rt` compile et tourne **avec** le
dialecte Rust :

```rust
#![dialect(Rust)]
use std::fmt::Debug;
fn main() {
    let boxed: Box<dyn Debug> = Box::new(vec![1, 2, 3]);
    println!("boxed={:?}", boxed);
}
```

Le même code en Rattle pur (sans `#![dialect(Rust)]`) est refusé.

**Attendu vs obtenu.** Attendu : dispatch dynamique utilisable en Rattle pur
(handlers, plugins, erreurs hétérogènes). Obtenu : erreur `lost-value`
(valeur impossible à dropper) en Rattle pur ; OK seulement en dialecte Rust.

**Contournement dans AURA.** Aucun dispatch dynamique dans le squelette
(types concrets partout) ; le dialecte Rust reste une porte de sortie à
évaluer, au prix de sortir du Rattle pur prouvable.

### 10. `async fn` compiles but there is no async runtime / `block_on`

- **Gravité :** gênant
- **Type :** demande de fonctionnalité
- **Version :** v0.1.0-preview.2

**Repro minimal** (sonde `probes/async_probe.rt`) :

```rust
async fn compute(x: i32) -> i32 { x * 2 }
#[unconfined]
fn main() {
    let f = compute(21);
    println!("future cree");
    let _ = f;
}
```

**Attendu vs obtenu.** Attendu : un moyen d'exécuter la future (runtime
minimal, `block_on`, ou documentation disant que c'est hors périmètre).
Obtenu : `async fn` compile, la future est créée, mais aucun runtime n'est
fourni (pas de tokio, aucun `block_on` testé/trouvé).

**Contournement dans AURA.** Architecture thread-par-client + sockets
bloquantes/non-bloquantes maison (`set_nonblocking`, poll manuel vérifiés),
qui fonctionne (20 clients statut en parallèle, 0 erreur).

### 11. All IO functions must be `#[unconfined]`: no contract can cover IO

- **Gravité :** gênant
- **Type :** demande de fonctionnalité
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de sonde dédiée : dans le squelette serveur comme dans
les modules portés, toute fonction qui fait de l'IO doit être marquée
`#[unconfined]`, et aucun contrat `requires`/`ensures` ne la couvre. Les
fonctions de logique pure, elles, se prouvent (redstone, inventaire,
génération, varint).

**Attendu vs obtenu.** Attendu (à terme) : des spécifications/contrats pour
les primitives IO, pour que le théorème d'un serveur couvre aussi ses
frontières. Obtenu : la preuve couvre la logique, l'IO reste hors contrat —
assumé et dit honnêtement par l'outil, mais c'est la limite structurelle du
« serveur prouvé ».

**Contournement dans AURA.** Séparation stricte : noyaux logiques prouvés
d'un côté, IO `#[unconfined]` minimale de l'autre.

### 12. Default proof tactic cannot handle float noise code (NaN, float→int) or negative `i32 as u32` casts

- **Gravité :** gênant
- **Type :** demande de fonctionnalité (preuve)
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de sonde minimale : le cas réel est le worldgen AURA
porté par w3 (`hash2i`, `smooth`, `value_noise`, fBm en f32 ; sorties
bit-identiques à Rust). `cargo-rattle prove` sur le programme complet échoue
avec **151 buts ouverts** : casts `i32` négatif → `u64` dans `hash2i`, NaN
flottants dans `smooth`/`value_noise`, overflow `xi+1`, conversions
float→int. Même famille dans le rapport principal : `i32 as u32` sur valeurs
négatives non prouvable directement, `len() as u32` à remplacer par
`try_from`, indexations sans invariant de boucle à remplacer par
`get`/`get_mut`.

**Attendu vs obtenu.** Attendu : tactiques/contrats std pour les casts
signé→non-signé et les flottants bornés, ou exemples documentés de preuve de
code numérique flottant. Obtenu : preuve du worldgen flottant impossible sans
contrats + invariants AnTT écrits à la main (gros travail) ; seule la partie
entière bornée se prouve (`varint_len` : 1 ≤ longueur ≤ 5 pour tout `i32`,
`hash2i` version u32 `#[total]`).

**Contournement dans AURA.** Brancher `v < 0 → 5` avant le cast dans
`varint_len`, passer par `to_le_bytes`/`from_le_bytes` et `try_from`
ailleurs, réécrire le BFS redstone en `usize` pur sans modulo ; worldgen
flottant laissé non prouvé (vérifié à l'exécution, checksums identiques).

### 13. `cargo-rattle prove` takes tens of seconds and lots of RAM on small modules

- **Gravité :** gênant
- **Type :** bug (performance outil)
- **Version :** v0.1.0-preview.2

**Repro minimal.** Prouver n'importe quel petit module de l'expérience :
`hello` généré par `cargo-rattle new` prouvé en 51 s (59 s mur) ; modules
AURA de 52 à 349 lignes prouvés en 13 à 78 s (redstone 43,6–46,9 s,
inventaire 54,9–77,5 s, chunkgen 12,9 s, varint 24,2 s) ; 3 itérations
ratées de w4 à ~69/48/39 s avant correction. L'outil signale lui-même
« memory is short », avec des jobs AnTT qui attendent (VM à RAM partagée,
à prendre en compte). À comparer : compilation simple 0,15–1,9 s.

**Attendu vs obtenu.** Attendu : boucle de feedback de preuve compatible avec
l'itération sur un serveur de plusieurs milliers de lignes. Obtenu : dizaines
de secondes par petit package, échec rapide (~8 s) quand un but bloque —
c'est le vrai coût d'adoption, plus que le runtime.

**Contournement dans AURA.** Prouver par petits modules séparés plutôt que le
serveur entier ; corriger les buts par lots entre deux `prove`.

### 14. Proved binaries run ~33–37 % slower than Rust `-O` (release builds are on par)

- **Gravité :** gênant
- **Type :** bug (performance)
- **Version :** v0.1.0-preview.2

**Repro minimal.** Bench propre (`BENCH-CLEAN.md`, machine au calme,
checksums identiques des deux côtés, médianes) :

| Module | Rattle release | Rattle prouvé | Rust `-O` |
|---|---:|---:|---:|
| Redstone (20 000 recomputes 33×33) | 127,0 ms | 176,1 ms | 132,9 ms |
| Inventaire (100 000 cycles) | — | 12,5 ms | 9,1 ms |
| Worldgen (2000×49 chunks + 10M varints) | 6 588,9 ms | — | 7 234,7 ms |

**Attendu vs obtenu.** Attendu : le binaire prouvé, qui est celui qu'on veut
déployer, au niveau d'optimisation du build release. Obtenu : release ≈ Rust
(redstone −4 %, worldgen 9 % plus rapide), mais prouvé +33 % (redstone) à
+37 % (inventaire, petit programme) vs Rust — le build de preuve ne semble
pas optimisé au niveau release.

**Contournement dans AURA.** Aucun pour l'instant : choix entre binaire
release rapide non prouvé et binaire prouvé plus lent. (Point positif à ne
pas perdre : binaires Rattle ~2,2× plus petits que Rust strippé.)

### 15. TCP read timeout is reported as `ErrorKind::WouldBlock` instead of `TimedOut`

- **Gravité :** gênant
- **Type :** bug
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de code dans les rapports : sonde w2 `nonblocking_ok`
/ tests TCP — `set_read_timeout` fonctionne, mais l'erreur obtenue à
expiration a `kind=WouldBlock` au lieu de `TimedOut` (différence vs Rust, où
`WouldBlock` signale le non-bloquant, vérifié par ailleurs :
`nonblocking_accept_err kind=WouldBlock`).

**Attendu vs obtenu.** Attendu : `ErrorKind::TimedOut` pour un timeout de
lecture, distinct du `WouldBlock` non-bloquant. Obtenu : les deux cas se
confondent sous `WouldBlock`.

**Contournement dans AURA.** Distinguer timeout et non-bloquant par le
contexte d'appel plutôt que par `ErrorKind`.

---

## Mineurs

### 16. `std::env::set_var` is missing

- **Gravité :** mineur
- **Type :** manque std
- **Version :** v0.1.0-preview.2

**Repro minimal** (sonde `env_set_var` de w2) :

```rust
#[unconfined]
fn main() {
    std::env::set_var("RATTLE_W2_TEST", "42");
    println!("{:?}", std::env::var("RATTLE_W2_TEST"));
}
```

**Attendu vs obtenu.** Attendu : `set_var` comme en Rust (`env::var`,
`args`, `current_dir` existent). Obtenu : erreur de compilation
`nothing named set_var is in scope`.

**Contournement dans AURA.** Aucun besoin réel dans le squelette (port en
argument CLI) ; configuration par arguments plutôt que par environnement
muté.

### 17. `Box<dyn Error>` has no `From<&str>`

- **Gravité :** mineur
- **Type :** manque std
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de code exact dans les rapports : `Result` + `?`
fonctionnent, mais convertir un `&str` en `Box<dyn Error>` via `?`/`From`
échoue, là où Rust l'accepte.

**Attendu vs obtenu.** Attendu : `From<&str>` (et `From<String>`) pour
`Box<dyn Error>`. Obtenu : frottement de portage, erreur de type.

**Contournement dans AURA.** Passer par `String` pour les erreurs
(`Result<_, String>` dans les sondes, ex. `parse_pair` de `probes/misc.rt`).

### 18. Plain structs need `#[derive(Drop)]` in pure Rattle, otherwise `lost-value`

- **Gravité :** mineur
- **Type :** manque std / documentation
- **Version :** v0.1.0-preview.2

**Repro minimal.** La sonde `probes/misc.rt` déclare
`#[derive(Drop)] struct Circle { r: f64 }` ; sans cet attribut, une struct
ordinaire en Rattle pur est refusée en `lost-value`. En dialecte Rust, le
drop se comporte comme Rust, sans attribut.

**Attendu vs obtenu.** Attendu : drop implicite comme en Rust, ou message
d'erreur indiquant l'attribut à ajouter. Obtenu : `lost-value` à corriger
struct par struct lors d'un portage.

**Contournement dans AURA.** Ajouter `#[derive(Drop)]` aux structs portées.

### 19. `Mutex::lock` / `RwLock` / `JoinHandle::join` return values directly instead of `Result` (Rust porting friction)

- **Gravité :** mineur
- **Type :** demande de fonctionnalité / documentation
- **Version :** v0.1.0-preview.2

**Repro minimal.** Sondes `probes/threads.rt` et `probes/tcp_only.rt` :
`c.lock()` rend la garde directement (pas de poison), `h.join()` rend la
valeur (`join_value=42` chez w2), `rw.read()` idem. Le code Rust porté, qui
écrit `lock().unwrap()` / `join().unwrap()`, ne compile pas tel quel.

**Attendu vs obtenu.** Attendu : soit la compatibilité d'API Rust, soit une
page de migration documentant ces divergences (le choix « pas de poison »
est défendable, mais il doit être annoncé). Obtenu : divergence découverte à
la compilation, fonction par fonction.

**Contournement dans AURA.** Retirer les `.unwrap()` sur lock/join lors du
portage.

### 20. Proof of `usize` arithmetic needs explicit size bounds or `#![targets("x86_64-linux")]` (usize may be 32-bit)

- **Gravité :** mineur
- **Type :** documentation / demande de fonctionnalité
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de sonde dédiée : chez w1, le premier `prove` du
redstone a laissé 3 buts d'overflow (`make_grid`/`put`), puis des buts dans
la boucle BFS (division par `w`, overflow i32/usize) ; chez w4, 3 itérations
de `prove` ont échoué sur des buts `overflow_add` dans `main`/`count_id`
alors que les valeurs réelles sont minuscules. Sans `#![targets(...)]`,
`usize` peut être 32 bits, donc le prouveur exige des bornes explicites.

**Attendu vs obtenu.** Attendu : cible par défaut = plateforme hôte pour les
preuves, ou documentation/exemples montrant comment borner les tailles et
écrire les invariants de boucle (y compris `ensures` sur un `Vec` retourné,
ex. prouver `add_to_slots`/`propagate` de bout en bout). Obtenu : buts
d'overflow à corriger un par un, parfois en affaiblissant la preuve
(`wrapping_add` sur trois accumulations d'inventaire).

**Contournement dans AURA.** `requires` de bornes de taille,
`#![targets("x86_64-linux")]`, BFS réécrit en `usize` pur sans modulo,
`wrapping_add` là où la borne n'est pas déductible.

### 21. Proofs only on Linux x86-64; no compiler download for macOS, Windows builds without proofs

- **Gravité :** mineur
- **Type :** demande de fonctionnalité
- **Version :** v0.1.0-preview.2

**Repro minimal.** Pas de code : d'après le package, Linux x86-64 prouve,
Windows build sans preuves, Mac sans download du compilateur. L'installation
Linux vérifiée fait 3,3 Go sur disque (compilateur + std compilée + kit de
preuves AnTT).

**Attendu vs obtenu.** Attendu (à terme) : preuves sur les plateformes de
développement courantes. Obtenu : une seule plateforme prouve ; limite
connue d'une preview, à suivre plutôt qu'à reprocher.

**Contournement dans AURA.** Développement et preuves sur la VM Linux
x86_64 ; aucun besoin Windows/Mac pour le serveur.

---

## Non-issues écartées (non imputables à Rattle, ou déjà assumées)

- **UDP : `send_to` = EPERM / `PermissionDenied`.** Écartée : **Python reçoit
  le même EPERM sur cette VM** — blocage du sandbox réseau, pas Rattle
  (`bind` OK des deux côtés). Le query Minecraft UDP reste simplement à
  retester hors sandbox avant toute conclusion.
- **Preview non auditée, checker non vérifié, « use it only on code that you
  trust ».** Écartée : annoncé honnêtement par le README du package et par
  l'outil ; c'est le threat model assumé de la preview, pas un bug découvert.
- **Vitesse d'exécution du build release.** Écartée : bench propre à égalité
  avec Rust (redstone −4 %, worldgen 9 % plus rapide, checksums identiques) ;
  le « 1,2× plus lent » du bench swarm était un artefact de machine saturée
  (load ~8,7). Seul le surcoût du binaire **prouvé** est une issue (n° 14).
- **Taille des binaires.** Écartée : 89–310 Ko, ELF static-pie, ~2,2× plus
  petits que Rust strippé à algorithme égal ; RSS du squelette serveur
  ~812–824 Ko. Rien à signaler.
- **Correction fonctionnelle des modules portés.** Écartée : redstone,
  inventaire, worldgen et varint donnent des résultats identiques à AURA/Rust
  (checksums et accumulateurs égaux, sorties worldgen bit-identiques,
  roundtrip varint exact jusqu'à 4 294 967 295) ; le squelette passe statut/
  ping, login, 25 chunks, keepalive et 20 clients parallèles sans erreur.
- **Preuves des noyaux arithmétiques.** Écartée : contrats redstone,
  inventaire, génération et varint prouvés par la tactique par défaut, sans
  invariant AnTT manuscrit ; les refus du prouveur en cours de route
  (indexations, débordements, casts) ont attrapé de vrais bugs silencieux
  potentiels. Les limites restantes sont les issues 1, 11, 12 et 20.
- **Installation.** Écartée : script inspecté avant exécution, pas de root,
  pas de télémétrie, sha256 vérifié contre `release.json` et `SHA256SUMS`
  (« Checksum ok »), aucun fichier de shell touché avec `--no-modify-path`.

## Rencontrés pendant la v2 (24 décembre 2026, serveur jouable 1 514 lignes)

La v2 (génération réelle, compression, mouvement/chat/blocs diffusés,
inventaire, redstone basique) a compilé du premier coup en release et passe
17/17 tests faux clients. Aucun nouveau bug compilateur ; les problèmes
rencontrés confirment des issues déjà listées, avec l'impact concret :

- **Issue 5 (pas de zlib) — confirmée et contournée** : déflateur DEFLATE
  Huffman fixe écrit à la main (~200 lignes, LZ77 par hachage 3 octets).
  Résultat mesuré : login + 25 chunks générés = 104 050 octets sur le fil
  contre ~1,5 Mo bruts (~15×). Reste manquant : l'**inflate** — un paquet
  client compressé (≥ seuil) ferme la connexion ; en pratique les paquets
  client 1.8.9 restent sous 256 octets, mais un client qui envoie un gros
  paquet (livre signé, gros payload plugin) serait déconnecté.
- **Issue 3 (pas de mpsc) — confirmée** : diffusion aux joueurs faite en
  collectant les `Arc<Mutex<TcpStream>>` sous verrou puis envoi hors verrou ;
  fonctionne, mais chaque broadcast alloue un Vec de clones d'Arc.
- **Issue 8 (pas de `wait_timeout`) — contournée autrement** : keepalive
  piloté par `set_read_timeout(5s)` sur le socket + distinction
  timeout/fermeture via `ErrorKind` (voir issue 15 : `WouldBlock` accepté
  comme timeout).
- **Issue 2 (panic = SIGILL) — discipline maintenue** : zéro
  `unwrap`/`expect`/indexation directe dans les 1 514 lignes ; toutes les
  entrées réseau passent par `get`/`checked_add`/`clamp`/`is_finite`.
  C'est tenable mais rien dans l'outillage ne le vérifie (un lint
  « no-panic » serait une demande de fonctionnalité utile aux serveurs).
- **Issues 18/19 (derive Drop, lock sans Result) — confirmées** sur les
  structs `Shared`/`PlayerInfo`/`BitWriter` : `#[derive(Drop)]` requis,
  `lock()` direct. Friction de portage Rust, pas de blocage.
- **Positif, à ne pas transformer en issue** : `HashMap<(i32,i32,i32), u16>`,
  `HashSet`, `Vec::retain`, closures capturantes, `div_euclid`/`rem_euclid`,
  `f64::clamp`/`is_finite`/`from_bits`, `try_clone` de socket partagée entre
  threads : tout compile et tourne comme en Rust. Binaire release 448 Ko,
  RSS ~1 Mo avec joueurs connectés, login complet ~101 ms.

## Notes v3 (24 décembre 2026, serveur 3 412 lignes, 17/17 + 23/23 tests)

Aucun nouveau bug compilateur bloquant. Confirmations/impacts :

- **Issue 5 (pas de zlib) — inflate maintenant écrit à la main** (~326 lignes,
  anti zip-bomb, fuzz 3000 mutations sans crash) : la compression marche
  dans les deux sens, mais c'est ~530 lignes de codec à maintenir faute
  d'index de crates (issue 4).
- **Issue 2 (panic = SIGILL) — discipline maintenue** sur 3 412 lignes :
  zéro unwrap/indexation sur entrées réseau. Demande inchangée : un lint
  ou mode « no-panic » vérifiable.
- **Issue 3 (pas de mpsc) — confirmée à plus grande échelle** : boucle de
  tick globale + broadcast par collecte d'`Arc<Mutex<TcpStream>>`.
- **Positif** : `entry().or_insert_with`, closures capturantes dans les
  recettes, tuples 7-éléments, `match` sur `&str` avec alternatives,
  threads détachés pour boutons redstone : tout compile comme en Rust.
  Binaire 653 Ko, RSS ~4,8 Mo après stress 50 bots.

## Notes v4 (24 décembre 2026)

- Aucun nouveau bug bloquant du langage rencontré pendant l'intégration v4
  (craft motifs, four 200 ticks, enchantement NBT, alambic, commerce,
  lumière BFS, A*, projectiles, piston 12, hopper).
- Frottements confirmés : prove tout-ou-rien lent, pas de mpsc, panic =
  abort, pas d'index de crates (zlib/NBT/JSON maison), `#[derive(Drop)]`
  obligatoire et erreurs en cascade si oublié.
- Rien posté sur GitHub.

## Notes v5-v7
- Aucun nouveau bug bloquant du langage ; build release 5 430 lignes OK.
- Tests timing four v4 instables sous charge swarm (15-16/17, 17/17 au calme).

## Notes v8 (24 décembre 2026, intégration 11 638 lignes)

- Aucun nouveau bug compilateur bloquant : 304 fonctions, build
  release ~6 s, binaire 1 849 600 o, 0 prouvée (1 contrat non vérifié).
- Frottements confirmés à grande échelle : `#[derive(Drop)]` sur chaque
  struct (oubli = erreurs en cascade), pas de mpsc (dispatch plugins
  pur sous lock monde, borné par budget, faute de canal), panic = abort
  (discipline anti-unwrap sur 11,6k lignes), pas d'index de crates
  (zlib/NBT/JSON/loot/recettes maison), prove tout-ou-rien inutilisable
  sur le programme entier (noyaux prouvés séparément seulement).
- Souhait : lint no-panic vérifiable, prove incrémental par fonction,
  std::sync::mpsc, index de crates ou zlib std.
- Rien posté sur GitHub (en attente du go de Wade).

## Notes v9-v10 (24 décembre 2026)
- Aucun nouveau bug langage bloquant. Deux bugs applicatifs trouvés et corrigés côté serveur (pas des issues Rattle) : setpvar/addpvar écrivaient dans la map vars au lieu de pvars ; l'action cooldown était parsée mais jamais appliquée au dispatch.
- Intégration table 366 recettes : renommages nécessaires pour éviter collisions de noms dans le fichier unique (Recipe/k/WILD déjà pris) ; pas de modules multi-fichiers simples constaté dans notre usage, tout reste en un main.rt de 12 194 lignes.
- Build release ~7-11 s, binaire 1 971 504 o, 318 fonctions, 0 prouvée dans l'ensemble (noyaux prouvés dans les modules w1/w4/w9/w11/w12/w14).

## Notes v11-v12 (24 décembre 2026)
- Collage 4 modules (8 041 lignes) dans main.rt : 20 126 lignes, 751 fonctions, build release OK, 0 prouvée ensemble.
- Aucun nouveau bug compilateur bloquant. Frottements : constructeurs libres (gamerules_new/worldborder_new) au lieu de ::new, slicing &buf[1..] refusé (skip/cloned/collect), collisions noms fichier unique (renommages gl_/ent_/mech_/proto_ nécessaires), prove tout-ou-rien toujours inutilisable à cette échelle.
- Auth w21 non activée : pas de transport HTTPS/TLS dans la std, clé Yggdrasil absente.
- Rien posté sur GitHub.

## Notes v13 GenLayer (24 décembre 2026, biome branché)
- Aucun nouveau bug compilateur. Build release 11,3 s, binaire
  2 253 552 o, 776 fonctions, 0 prouvée (famille prove tout-ou-rien).
- **Rivière 33 % — cause et correctif** : la branche RiverInit n'était
  zoomée que 2 fois avant River, alors que les ids RiverInit sont
  uniques par cellule : presque chaque cellule était une frontière,
  donc rivière (34,7 % des échantillons pas 16 sur -1024..1024 seed
  424242, 48,0 % seed 123456789, réplique Python validée sur
  spawn/village/temple). Chaque zoom supplémentaire divise la part
  rivière par ~2. Correctif : 7 zooms (stages 21,22,25,26,27,28,44)
  avant River/Smooth, dans w18 et dans le `gl_` de main.rt.
  Résultat : rivière 2,6 % (seed 424242) / 5,4 % (seed 123456789),
  océan inchangé 44,4 % sur cet échantillon ; w18 : river
  1108/14400 = 7,7 %, ocean 18,8 %, 35 ids distincts, 21/21 tests.
- Écart assumé : notre Zoom fait modeOrRandom sur les 3 enfants
  non-(pair,pair), vanilla fait choice2 sur les bords. Le passer en
  vanilla exact change tout (océan 44,4 % -> 19,8 % sur l'échantillon,
  spawn en océan) : non fait en v13, à décider avec la hauteur Perlin.
- Biome branché avec shim `gl_biome_for_generation` (hauteur fbm
  découplée : océan/plage GenLayer seulement si h <= 68, sinon biome
  terrestre stage 41, plaine en dernier recours ; ids mutés +128
  ramenés à l'id fonctionnel pour la génération, octet chunk brut).
  Spawn : octet biome plaine/plage/océan (25 chunks : 1:2657, 0:2546,
  16:1197 sur 6400 colonnes, rivière 0 %), hauteur inchangée.
- Cache partagé par chunk : une GlBiomeMap 48x48 (halo lumière + 8,
  pour couvrir les origines d'arbres des chunks voisins de l'anneau
  lumière ; en 32x32, tree_block retombait en requête isolée par bloc
  de canopée et le login 25 chunks passait à 1,7-3,8 s). Avec 48x48 :
  login + 25 chunks 0,98-1,24 s (baseline v12 mesurée 1,34-1,52 s,
  VM partagée). Octets biome vérifiés colonne par colonne contre la
  chaîne corrigée : 6400/6400.
- Temple : test biome désert retiré (GenLayer (384,128) = marais),
  temple une région sur deux (seed_h impair) hors désert assumé,
  ré-ancrage gl_structure_at en phase 2.
- Requêtes isolées restantes : block_at/generated_block sans map
  ~0,08 ms quand le biome est nécessaire (calcul rendu paresseux :
  structure/bedrock/grotte/arbre/air ne le demandent plus). Boucles
  physique/A* à surveiller ; vrai correctif = cache de chunks Shared
  (déjà noté v11), pas un cache global par bloc.
- Non touché : double creusement cave_at (spaghetti) + worms dans
  chunk_payload, biome_temp/biome_wet morts (rollback main-v12.rt.bak),
  en-tête du plan v11 dans main.rt avec les anciens chiffres rivière
  (historique, remplacé par cette note et les commentaires v13).
- Rien posté sur GitHub.

## Notes v13-v14 (consolidation)
- EntStore autorité : /kill @e pendant/after ombre perdait le Destroy
  (course réconciliation + armure naturelle) ; corrigé v14, test_v8
  17/17. Propriétés enchantement test_v4 intermittentes (16/17).
- Recompte checklist : tableau 327 lignes (pas 329), colonne v5
  5/233/89 = 37,2 % ; promotions v8-v13 encore en prose, à reporter
  ligne par ligne en v15. Aucun nouveau ✅ strict revendiqué.
- Rien posté sur GitHub.

## Notes v15-v16 (intégrateur)
- Recompte checklist corrigé : 329 lignes vanilla, base réelle
  5 ✅ / 235 🟡 / 89 ❌ = 37,2 % (l'ancien 327 / 233 était faux,
  deux lignes avec `|` dans les notes décalaient le comptage).
  Promotions v8-v16 reportées ligne par ligne (colonne v15) :
  5 ✅ / 268 🟡 / 56 ❌ = 42,2 % stricte, aucun nouveau ✅.
- Zoom/FuzzyZoom vanilla exacts v15 : bords choice2(a,c)/(a,b),
  diagonale modeOrRandom (choice4 fuzzy), reseed par cellule parente
  (2px,2pz), tirages vertical puis horizontal consommés même
  inutilisés. Changement de monde assumé WORLDGEN 2 : edits absolus
  conservés, terrain régénéré différent. Spawn y=64, biomes 25 chunks
  marais 50,5 % / océan 26,4 % / plage 10,1 % / rivière 7,8 %.
  Shim hauteur conservé ; hauteur Perlin + recherche spawn restent
  le couplage suivant, pas fait.
- Interactions entités + commerce par entité + persistance M2/VILL
  testés faux client setup 10/10, verify après restart 4/4.
  Cache chunks payload borné 64, versions chunk+voisins halo.
- v16 server.properties/favicon/seed/actionbar/inventaire/jukebox
  testés 7/7 instance fraîche. online-mode=true avertit seulement :
  pas de transport TLS/auth Mojang en std Rattle (issue déjà notée).
- Régressions état vierge v15 : v2 17/17, v3 23/23, v4 16/17
  (enchantement intermittent), v5 31/31, v8 17/17, v9 10/10,
  v11 11/11, v13 21/21, v13 entités 24/24.
- Rien posté sur GitHub.

## Notes v17-v18 (integrateur)
- Aucun nouveau probleme compilateur bloqueur rencontre : build
  release ~8 s, 798 fonctions, 0 prouvees (contrats IO toujours
  bloques par Condvar/unconfined, issues deja notees).
- Ecarts assumes documentes dans FEATURES-RATTLE.md : random tick
  echantillonne autour des joueurs (pas sections vanilla), peche
  sans entite flotteur, beacon effet unique, monument simplifie,
  auth Mojang/RSA/AES toujours non branches (crypto presente mais
  pas de transport HTTPS/TLS std), Anvil absent, protocoles
  modernes absents, capes absentes, hors-1.8.9 (igloo/meule/
  bouclier/elytres) laisses ❌ volontairement.
- Couverture stricte 42,2 % -> 48,5 % (5 ✅ / 309 🟡 / 14 ❌).
- Rien poste sur GitHub.

## Notes v19 (integrateur)
- Aucun nouveau probleme compilateur bloqueur : build release
  ~8-9 s, 895 fonctions, 0 prouvees, 4 contrats non verifies
  (memes blocages Condvar/unconfined deja notes).
- Halo lumiere 15 : payload chunk plus lourd, cache versions
  chunk+voisins conserve ; bench streaming a surveiller, repli
  halo 8 documente si regression >x1.5.
- Ecarts assumes : random tick echantillonne autour des joueurs
  (probabilites exactes conditionnelles, pas sections vanilla),
  blocklight ponctuel traverse les murs et ignore sources
  generees, NBT inventaire tuple legacy + side-map nom seulement
  (pas tous slots/conteneurs), AABB items/falling simplifiee,
  village unique suivi, pas de pathfinding porte villageois.
- Couverture stricte 48,5 % -> 48,6 % (5 ✅ / 310 🟡 / 13 ❌).
- Rien poste sur GitHub.

## Notes v20 (integrateur)
- Build release ~12 s, 975 fonctions, 0 prouvees.
- Auth online-mode toujours bloque : crypto RSA/AES presente
  mais morte, pas de client HTTPS/TLS std, refactor flux
  chiffre requis. Capes : textures offline non rendues sans
  propriete signee. Protocoles modernes : rejet propre seulement.
- Puits desert non observe (1/1000), generique credits non
  teste dragon vaincu, Anvil hauteur 128/inventaires vides.
- Couverture stricte 48,6 % -> 49,4 % (5/315/8).
- Rien poste sur GitHub.

## Notes v21-v22 (24 dec 2026, rien poste)
- Aucun nouveau bloqueur compilateur : build release ~10 s,
  976 fonctions, 0 prouvees. Memes limites preuve/IO.
- Borrow checker : snapshot Option requis avant insertion
  saved_players pendant iteration players (comportement
  sain, pas une issue a poster).
- Outil interne obsolete : test_client.py ne gere pas Set
  Compression ; ne pas l'utiliser comme smoke login.


## Notes v23-v24 (25 décembre 2026, rien posté)
- **Positif majeur — support multi-fichiers `mod` confirmé** : `cargo-rattle 0.1.0-preview.2` résout, compile et lie nativement plusieurs fichiers `.rt` (`mod v24_world; mod v24_gameplay; mod v24_entities_proto;`), y compris les appels croisés `crate::` et les structs `pub #[derive(Drop)]`. Compilation release complète de **41 477 lignes / 1 511 fonctions** en **11,89 s**, binaire **3 292 536 octets**.
- **Friction mineure rencontrée** : dans `src/v24_world.rt`, usage d'un helper explicite `v24_abs_i32(x)` préféré à `i32::abs` pour la compatibilité stricte Rattle Foundation.
- Aucun nouveau bloqueur compilateur ; mêmes limites connues sur `panic = SIGILL` (discipline zéro `.unwrap()`/`.expect()`/`panic!()` tenue sur les 3 modules v24, 307/307 tests unitaires passés), absence de TLS/HTTPS std (auth Mojang et RSA/AES fil restent volontairement désactivés), absence de `mpsc`.
- **Rien posté sur GitHub.**


## Notes v25 (25 décembre 2026, rien posté)
- **7 fichiers `.rt` modulaires (`mod` natif `cargo-rattle 0.1.0-preview.2`)** : **48 602 lignes**, **1 767 fonctions**, compile release en **13,23 s**, binaire **3 330 600 octets**. Aucune limite de taille/mémoire/ICE atteinte à ~48,6k lignes.
- **Zéro `.unwrap()`/`.expect()`/`panic!()`** dans les 6 nouveaux modules v24+v25 (525/525 tests unitaires Rattle PASS).
- **TLS / HTTPS absent de la `std` Rattle** : contourné proprement par l'adaptateur sidecar loopback optionnel `auth-proxy=` (`OFF` par défaut, HTTP/1.1 `/hasJoined` + `textures`/capes signées sur `127.0.0.1` uniquement, vérifié via mock HTTP `MOCK_AUTH_PROXY_OK`).
- **Rien posté sur GitHub.**

---

## Note d'expérience v26 (25 décembre 2026 — NE RIEN POSTER)

- **Échelle compilateur confirmée** : `cargo-rattle 0.1.0-preview.2` compile un projet multi-fichiers (`mod` natif) de **49 638 lignes `.rt` / 1 773 fonctions** en **12,80 s** (`--release`, binaire **3,5 Mo**, RSS boot **1 956 Ko**).
- **Manque std confirmé (blocage auth Mojang / RSA-AES / capes)** : aucun transport **TLS/HTTPS** natif ni crypto RSA/AES standard dans `std` ni index de paquets ; contourné en sécurité par le mode **offline 1.8.9** + un réglage optionnel OFF par défaut `auth-proxy=` loopback vers un sidecar TLS externe.
- **Friction d'indexation / emprunts (gênant mineur)** :
  - L'indexation directe `bs[i - 1]` reste à éviter (risque SIGILL/abort non rattrapable par `catch_unwind` — utiliser `.get()`).
  - Les champs `struct` empruntés mutuellement (`g.players.iter()` puis `&mut g.world_rng`, ou `g.mobs.iter_mut()` puis `g.charged_creepers.insert(...)`) déclenchent `borrow-conflict` (attendu, contournement simple par copie locale des scalaires).
