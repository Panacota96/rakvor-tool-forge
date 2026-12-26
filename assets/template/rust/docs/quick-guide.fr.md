> La version de référence est la version anglaise ([quick-guide.md](quick-guide.md)) ; cette traduction la suit.

# Guide rapide

<!-- forge:domain -->
RV HashInv est l'outil d'enregistrement des éléments de preuve de la suite Rakvor. Il lit chaque élément qu'on lui
confie (un fichier, un dossier ou une liste de fichiers) sans le modifier. Il calcule l'empreinte de chaque fichier
avec un ou deux algorithmes, détecte le type réel du fichier d'après ses premiers octets et signale les anomalies :
fichiers vides, extensions qui ne correspondent pas au contenu, programmes sous un autre nom et doublons. Il rédige
des rapports pour l'expert et pour le client, et inscrit chaque action dans un journal d'audit chaîné par empreintes.
Ses constatations sont des **signaux, pas des verdicts** : chacune dit ce qu'elle montre et ce qu'elle ne prouve pas.
Un fichier sans constatation n'est pas prouvé authentique, et une constatation ne montre ni qui a modifié un fichier,
ni quand, ni pourquoi. Cette page couvre les cinq tâches les plus courantes. Le guide complet est
[usage.fr.md](usage.fr.md), et toutes les options figurent dans [usage-cli.md](usage-cli.md) (en anglais, généré à
partir de `--help`).
<!-- /forge:domain -->

```mermaid
flowchart LR
    E[/"Éléments de preuve<br/>fichier, dossier ou liste"/] --> S["1 · scan"]
    E --> SC["2 · scan --case-dir"]
    S --> O[("rakvor-out/<br/>journaux + rapports")]
    SC --> C[("Dossier de l'affaire<br/>registre + journal de l'affaire + exécutions")]
    O --> VL["3 · verify-log"]
    C --> VC["4 · verify-case"]
    O -. "exécution hors ligne" .-> TS["5 · timestamp"]
    TS --> VL
```

## Deux façons de l'utiliser

| Mode | Programme | Quand l'utiliser |
| --- | --- | --- |
| Application de bureau (GUI) | `rv-hashinv-gui.exe` (menu Démarrer : *RV HashInv*) | Windows 10/11. On choisit les éléments et les options dans une seule fenêtre, puis on clique sur **Lancer l'analyse**. |
| Ligne de commande (CLI) | `rv-hashinv.exe` | Scripts, traitements par lots et commandes de vérification (`verify-log`, `verify-case`, `timestamp`). |

Les deux utilisent le même moteur. Avec les mêmes éléments et les mêmes options, ils donnent les mêmes empreintes et
les mêmes constatations, et écrivent les mêmes fichiers.

## Application de bureau : le rôle de chaque bouton

Rien n'est écrit sur le disque avant le clic sur **Lancer l'analyse**. Chaque modification faite avant est gardée
en mémoire, puis inscrite dans le journal d'audit de l'exécution sous forme d'entrée `ui_*` au démarrage.

| Bouton ou case | Ce qu'il fait | Ce qu'il écrit |
| --- | --- | --- |
| **Ajouter des fichiers…** | Ouvre le sélecteur de fichiers de Windows et ajoute les fichiers choisis à la liste des éléments. | `ui_input_added` (une par fichier) |
| **Ajouter un dossier…** | Ajoute un dossier entier. | `ui_input_added` |
| **Ajouter le chemin** | Ajoute le chemin saisi dans la zone voisine (la touche Entrée fait de même). | `ui_input_added` |
| Glisser-déposer | Les fichiers ou dossiers déposés sur la fenêtre sont ajoutés à la liste des éléments, comme avec **Ajouter des fichiers…**. | `ui_input_added` |
| **x** (à côté d'une entrée) | Retire cette entrée de la liste des éléments. | `ui_input_removed` |
| **Inclure les sous-dossiers** | Cochée par défaut : les dossiers sont lus avec leurs sous-dossiers. | `ui_recursive_changed` |
| **Parcourir…** à côté de **Dossier de l'affaire** | Choisit le dossier partagé de l'affaire. Le dossier de sortie devient alors `<affaire>/runs/rv-hashinv/<RUN-ID>` et n'est plus modifiable. | `ui_case_dir_changed` |
| **Parcourir…** à côté de **Dossier de sortie** | Choisit où `logs/` et `reports/` sont écrits (par défaut `rakvor-out`). | Rien avant l'exécution : le dossier utilisé est consigné dans `environment.json` |
| **Horodatage de confiance** : **Le demander (n'envoie qu'une empreinte au serveur)** (case) et **Adresse de la TSA** | Coché par défaut. Demande à l'autorité RFC 3161 de cette adresse d'horodater le journal d'audit. | `ui_timestamp_changed` |
| **Parcourir…** à côté de **Certificat de signature (.p12/.pfx)** | Choisit votre certificat. Chaque rapport PDF est alors signé avec lui. Saisissez le **Mot de passe du certificat** dans le champ en dessous. Le mot de passe reste en mémoire et n'est jamais journalisé. | `ui_signing_certificate_changed` (le chemin seulement) |
| **Lancer l'analyse** | Lance l'exécution avec les réglages affichés. | `ui_start_clicked`, puis toute l'exécution (voir [Dossiers de sortie](#dossiers-de-sortie)) |
| **Annuler** | S'arrête après le fichier en cours de lecture et écrit des rapports partiels. | `item_cancelled`, `run_cancelled` |
| **Ouvrir le rapport** | Ouvre le rapport statistique (`statistics.<LANG>.html`) de l'exécution terminée. | Rien |
| **Ouvrir le dossier des journaux** | Ouvre le dossier `logs/<RUN-ID>` de l'exécution. | Rien |
| **Expert** et **Référence du dossier** (champs de texte) | Le nom de l'expert (par défaut, votre utilisateur Windows) et une référence facultative de l'affaire. | Rien avant l'exécution : l'expert est inscrit dans chaque entrée d'audit et chaque rapport, la référence sur les rapports |
| **ID des éléments** (panneau de résultat) | Après une exécution dans un dossier d'affaire, liste l'ID (E0001…) de chaque élément et son statut. Lecture seule. | Rien |
| **Avertissements** (panneau de résultat) | Liste les erreurs rencontrées pendant l'exécution. Lecture seule. | Rien ici : l'exécution consigne chaque erreur sous `item_error` |
| **Mode d'emploi** (barre du haut, à droite) | Ouvre l'aide de cette fenêtre : à quoi elle sert, les étapes, chaque champ (obligatoire ou facultatif, valeur par défaut, quoi saisir, ce qui le rend invalide) et ce qu'elle écrit. **Fermer** ou Échap la ferme ; **Ouvrir le guide** ouvre cette page depuis le dossier d'installation. Les champs obligatoires sont marqués ` *` dans la fenêtre, et chaque champ affiche sa signification au survol. | `ui_help_opened`, `ui_help_guide_opened`, `ui_help_closed` |

Cet horodatage n'est qualifié au sens d'eIDAS que si l'adresse est celle d'un prestataire de services de
confiance qualifié (QTSP) inscrit sur une liste de confiance de l'UE ; l'adresse par défaut (DigiCert) ne l'est pas.

Les sélecteurs (algorithmes d'empreinte, langue des rapports, langue de l'interface, fiche de traçabilité) sont aussi
consignés : `ui_hash_selection_changed`, `ui_language_changed`, `ui_interface_language_changed` et
`ui_jurisdiction_changed`.

## Aide intégrée : les champs de la fenêtre

Le même texte que le panneau **Mode d'emploi**, généré depuis `i18n/fr.json` (section `help`) : un test échoue si les deux diffèrent.

<!-- help:begin (generated from i18n help data: do not edit by hand) -->

### RV HashInv

Analyse les éléments que vous ajoutez (fichiers ou dossiers) sans les modifier : empreintes, type réel de fichier et anomalies, avec des rapports et un journal d'audit chaîné par empreintes. Avec un dossier d'affaire, il enregistre aussi les éléments dans l'affaire.

1. Ajoutez les éléments : Ajouter des fichiers..., Ajouter un dossier..., saisissez un chemin et appuyez sur Ajouter le chemin, ou glissez des fichiers sur la fenêtre.
2. Facultatif : remplissez Dossier de l'affaire pour travailler dans un dossier d'affaire partagé (le dossier de sortie est alors fixé par l'affaire).
3. Cochez un ou deux algorithmes d'empreinte.
4. Vérifiez la langue des rapports, le dossier de sortie, l'expert et la référence facultative, puis la fiche de possession, l'horodatage et le certificat de signature facultatif.
5. Appuyez sur Lancer l'analyse, suivez la barre de progression (Annuler écrit des rapports partiels), puis appuyez sur Ouvrir le rapport ou Ouvrir le dossier des journaux.

| Champ (tel qu'affiché) | Ce qu'il signifie | Obligatoire ? | Quoi saisir | Invalide si |
| --- | --- | --- | --- | --- |
| **Langue de l'interface** | Langue des libellés de la fenêtre et de cette aide. Elle ne change pas la langue des rapports. | Facultatif (par défaut : anglais) | Choisissez English, Español ou Français dans la liste (en haut à droite). | - |
| **1. Éléments de preuve** | Les fichiers et dossiers à analyser. Ils sont seulement lus, jamais modifiés. | Obligatoire | Ajouter des fichiers..., Ajouter un dossier..., un chemin saisi dans la zone (par exemple E:\preuves\photo.jpg) avec Ajouter le chemin ou Entrée, ou des fichiers déposés sur la fenêtre. | Rien d'ajouté et pas de dossier d'affaire (Lancer l'analyse reste désactivé) ; un chemin inexistant est signalé comme erreur. |
| **x** | Retire cette entrée de la liste (le fichier n'est pas touché). | Bouton | Cliquez sur x à côté de l'entrée. | - |
| **Inclure les sous-dossiers** | Lit les dossiers avec leurs sous-dossiers. | Facultatif (par défaut : cochée) | Cochez ou décochez. | - |
| **Dossier de l'affaire** | Un dossier d'affaire partagé qui relie les outils d'une affaire. L'exécution y est écrite et les éléments y sont enregistrés. | Facultatif (par défaut : vide (pas d'affaire)) | Un chemin de dossier, par exemple E:\CASE-014, ou Parcourir... ; laissez vide pour une exécution sans affaire. | Un dossier qui n'est pas une affaire pour un outil d'analyse, ou une référence d'une autre affaire : le lancement est refusé avec un message. |
| **2. Algorithmes d'empreinte (1 ou 2)** | Les algorithmes d'empreinte calculés pour chaque fichier. | Obligatoire | Cochez un ou deux parmi md5, sha1, sha256, sha512, sha3-256, blake3 (sha256 au départ) ; avec deux cochés, les autres sont désactivés. | Aucun algorithme ou plus de deux (la dernière case ne peut pas être décochée). |
| **Langue des rapports** | Langue des rapports : English, Español, Français ou les trois. | Facultatif (par défaut : la langue de l'interface) | Choisissez dans la liste. | - |
| **Dossier de sortie** | Où sont écrits logs\&lt;RUN-ID&gt; et reports\&lt;RUN-ID&gt;. Avec un dossier d'affaire, il est fixé par l'affaire et non modifiable. | Obligatoire | Un chemin de dossier, par exemple D:\rakvor-out, ou Parcourir... (prérempli avec rakvor-out). | Vide sans dossier d'affaire (Lancer l'analyse reste désactivé), ou un dossier non inscriptible. Un dossier situé dans un dossier de preuves est refusé avant toute écriture. |
| **Expert** | Votre nom tel qu'il figure dans le journal d'audit et les rapports. | Facultatif (par défaut : votre utilisateur Windows) | Texte libre, par exemple Expert 1. | - |
| **Référence du dossier** | Une référence imprimée sur les rapports ; pour un nouveau dossier d'affaire, elle est écrite une fois dans case.json. | Facultatif (par défaut : vide) | Texte, par exemple CASE-2026-014. | Avec un dossier d'affaire, une référence d'une autre affaire est refusée. |
| **Fiche de possession** | La fiche de possession jointe aux rapports : Colombie (Fiscalía) ou France (scellé). | Facultatif (par défaut : Colombie) | Choisissez dans la liste. | - |
| **Horodatage de confiance** | Demande au serveur de l'adresse d'horodatage affichée un horodatage (RFC 3161) du journal d'audit. Seule une empreinte est envoyée. | Facultatif (par défaut : cochée, l'adresse d'horodatage de DigiCert) | Cochez, et gardez ou saisissez l'adresse de l'autorité d'horodatage (une URL http:// ou https://). | Case cochée, une adresse vide désactive Lancer l'analyse. Autorité injoignable : l'exécution continue et un avertissement signale l'horodatage manquant (ajoutez-le plus tard avec la commande timestamp). |
| **Certificat de signature (.p12/.pfx)** | Votre certificat PKCS#12 (.p12 ou .pfx) : chaque rapport PDF est signé avec. Le fichier doit contenir une clé privée RSA. | Facultatif (par défaut : vide (PDF non signés)) | Un chemin de fichier ou Parcourir... ; laissez vide pour des PDF non signés. | Un fichier inexistant : le lancement est refusé avec un message. |
| **Mot de passe du certificat** | Le mot de passe du certificat de signature. Gardé en mémoire seulement, jamais écrit dans un journal. | Facultatif (par défaut : vide) | Le mot de passe du certificat. | Un mot de passe erroné : le certificat ne peut pas être ouvert et une erreur s'affiche. |
| **Lancer l'analyse** | Lance l'analyse avec les réglages affichés ; ils sont verrouillés pendant l'exécution. | Bouton | Cliquez (actif dès qu'un élément est ajouté ou qu'un dossier d'affaire est indiqué). | - |
| **Annuler** | S'arrête après le fichier en cours ; des rapports partiels sont écrits et l'annulation figure dans le journal d'audit. | Bouton | Cliquez (affiché pendant l'exécution). | - |
| **Ouvrir le rapport** | Ouvre le rapport de statistiques (HTML) de l'exécution terminée. | Bouton | Cliquez après l'exécution. | - |
| **Ouvrir le dossier des journaux** | Ouvre le dossier des journaux de l'exécution. | Bouton | Cliquez après l'exécution. | - |

Ce qu'il écrit et affiche:

- Sans dossier d'affaire : &lt;out&gt;\logs\&lt;RUN-ID&gt; (audit.jsonl, audit.log, hashes.csv, environment.json, timestamp-SEQ.tsr/.json) et &lt;out&gt;\reports\&lt;RUN-ID&gt; (statistics.json, .html et .pdf par langue, un dossier par élément).
- Avec un dossier d'affaire : &lt;CASE&gt;\runs\rv-hashinv\&lt;RUN-ID&gt;\logs et \reports, plus case.json, case-log.jsonl et evidence\registry.json/.csv dans le dossier de l'affaire.
- À l'écran : progression, temps écoulé et restant, comptes par gravité, les ID des éléments d'une exécution dans une affaire et les avertissements.
- Vos choix sont écrits dans le journal d'audit de l'exécution comme entrées ui_\* au lancement.

Les éléments de preuve ne sont jamais modifiés : les outils Rakvor les lisent seulement. Chaque résultat est un signal, pas un verdict : il dit ce qui a été observé, pas ce que cela prouve.
<!-- help:end -->

## Tâche 1 : analyser un fichier ou un dossier

1. Vérifiez une fois le programme sur ce poste : `rv-hashinv self-test` doit afficher `PASS` pour chaque algorithme
   (code de sortie 0).
2. Lancez l'analyse sur une copie vérifiée des éléments, jamais sur le support d'origine. Omettez `--no-timestamp`
   quand le poste peut joindre la TSA : l'exécution obtient alors aussi l'horodatage (`timestamp: ok …`).

   ```powershell
   rv-hashinv scan -i D:\evidence -r --hash sha256,md5 --lang es --case CASE-2026-014 --actor "Ana Ruiz" --no-timestamp
   ```

3. Lisez le résumé. Avec les éléments d'exemple, hors ligne (`--no-timestamp`), la commande ci-dessus affiche :

   ```text
   DONE  run 20261125T201247Z-464fbc
     items: 3  bytes: 234  errors: 0  elapsed: 0.1 s
     findings: high 0, medium 1, low 0, info 2
     timestamp: off
     report: rakvor-out\reports\20261125T201247Z-464fbc\statistics.es.html
     logs:   rakvor-out\logs\20261125T201247Z-464fbc
   ```

4. Ouvrez le fichier indiqué par `report:`. Puis, pour chaque élément, ouvrez `technical.<LANG>.html` (pour
   l'expert) ou `summary.<LANG>.html` (pour le client).

**Ce qu'il écrit :** `rakvor-out/logs/<RUN-ID>/` (journal d'audit, `hashes.csv`, `environment.json`) et
`rakvor-out/reports/<RUN-ID>/` (rapport statistique et, par élément, une revue technique, une synthèse et une fiche
de traçabilité).

**Comment lire le résultat :** `DONE` avec le code de sortie 0 signifie qu'il n'y a aucune constatation de gravité
élevée. `DONE (high-severity findings)` avec le code de sortie 3 est un résultat normal pour des éléments de preuve,
pas une erreur : ouvrez les éléments dont le statut est `problem`. Chaque constatation indique ce qu'elle montre et ce
qu'elle ne prouve pas. `timestamp: pending` signifie que l'autorité d'horodatage n'a pas pu être jointe (voir la
tâche 5).

<!-- forge:domain -->
Options de `scan` :

| Option | Ce qu'elle règle |
| --- | --- |
| `--input` (`-i`) | Un fichier ou un dossier à analyser. Répétez-la pour plusieurs. |
| `--input-list` (`-L`) | Un fichier texte avec un chemin par ligne. |
| `--recursive` (`-r`) | Lire aussi les sous-dossiers. |
| `--hash` (`-H`) | Un ou deux parmi md5, sha1, sha256, sha512, sha3-256, blake3 (par défaut sha256). |
| `--out` (`-o`) | Dossier de sortie (par défaut `rakvor-out`). Un dossier situé dans un dossier de preuves est refusé avant toute écriture. |
| `--lang` (`-l`) | Langue des rapports : en, es, fr ou all. |
| `--actor` (`-a`) | Nom de l'expert dans le journal d'audit et les rapports. |
| `--case` (`-c`) | Référence du dossier imprimée sur les rapports. |
| `--progress` (`-p`) | bar, jsonl (un événement JSON par ligne) ou none. |
| `--jurisdiction` (`-j`) | Fiche de traçabilité : co (Colombie) ou fr (France). |
| `--tsa-url` | Autorité RFC 3161 (par défaut `http://timestamp.digicert.com`). |
| `--no-timestamp` | Pas de demande d'horodatage (laboratoires hors ligne). |
| `--sign-cert` | Votre certificat `.p12`/`.pfx` : chaque rapport PDF est signé avec lui. |
| `--sign-pass-env` | La variable d'environnement qui contient son mot de passe (par défaut `RV_SIGN_PASSWORD`). |
| `--case-dir` | Le dossier partagé de l'affaire (tâche 2). |
| `--evidence` (`-E`) | ID des éléments enregistrés à examiner de nouveau (tâche 2). |
<!-- /forge:domain -->

## Tâche 2 : analyser dans un dossier d'affaire

<!-- forge:domain -->
1. Choisissez un dossier pour l'affaire, sur le volume de l'affaire, par exemple `D:\cases\CASE-2026-014`.
2. Lancez l'enregistrement. La première exécution crée l'affaire : indiquez donc `--case` et `--jurisdiction` :

   ```powershell
   rv-hashinv scan --case-dir D:\cases\CASE-2026-014 --case CASE-2026-014 --jurisdiction co -i E:\export -r
   ```

3. Lisez la dernière ligne du résumé :

   ```text
     case:   CASE-2026-014 (intake) registered 3 (new 3), verified 0, mismatched 0, not in registry 0
   ```

4. Plus tard, pour examiner de nouveau certains éléments enregistrés, indiquez leurs ID :
   `rv-hashinv scan --case-dir D:\cases\CASE-2026-014 --evidence E0001,E0002`.

**Ce qu'il écrit :** `case.json` (une seule fois, à la création), `case-log.jsonl`, `evidence/registry.json` et
`.csv` (ID `E0001`, `E0002`, …), et l'exécution dans `runs/rv-hashinv/<RUN-ID>/logs` et `/reports`.

**Comment lire le résultat :** `new` compte les fichiers enregistrés pour la première fois. Un fichier situé à un
chemin déjà enregistré dont le contenu a changé reçoit un nouvel ID et la constatation
`REGISTRY_PATH_CONTENT_CHANGED`. Un code de sortie 3 avant toute lecture signifie que le dossier de l'affaire a échoué
à la vérification : rien n'y a été écrit (exécutez la tâche 4). Le code de sortie 2 signale une erreur d'utilisation,
par exemple un dossier qui appartient à une autre affaire.
<!-- /forge:domain -->

## Tâche 3 : vérifier le journal d'audit d'une exécution

1. Indiquez à `verify-log` le dossier des journaux de l'exécution (ou le fichier `audit.jsonl` qu'il contient) :

   ```powershell
   rv-hashinv verify-log rakvor-out\logs\20261125T201247Z-464fbc
   ```

2. Lisez la sortie :

   ```text
   OK  19 entries, chain intact: rakvor-out\logs\20261125T201247Z-464fbc\audit.jsonl
       truncation not detectable without a timestamp or case record
       outputs: 38 verified of 38 recorded (md5, sha256)
   ```

3. Si l'exécution est horodatée, ajoutez `--tsa-ca <TSA roots.pem>` pour vérifier aussi la chaîne du certificat de
   la TSA à partir des certificats racine publiés par la TSA elle-même.

**Ce qu'il écrit :** rien. Il se contente de lire.

**Comment lire le résultat :** `OK` (code de sortie 0) signifie qu'aucune entrée n'a été modifiée, supprimée ni
réordonnée, que chaque jeton d'horodatage correspond, et que chaque rapport, `hashes.csv` et `environment.json` ont
toujours l'empreinte consignée dans le journal. `BROKEN` (code de sortie 3) liste un problème par ligne. La ligne
`truncation` indique ce qui prouve que le journal est complet ; sans horodatage ni trace dans l'affaire, la
suppression des dernières entrées ne peut pas être détectée. La révocation du certificat de la TSA n'est jamais
vérifiée.

## Tâche 4 : vérifier une affaire entière

1. Lancez `verify-case` sur le dossier qui contient `case.json` :

   ```powershell
   rv-hashinv verify-case D:\cases\CASE-2026-014 --rehash
   ```

2. Lisez la sortie :

   ```text
   OK  case CASE-2026-014: 4 case-log entries, 3 registered items, 1 runs verified: D:\cases\CASE-2026-014
       outputs: 38 verified of 38 recorded by the runs' audit logs
       re-hashed 3 of 3 registered items: 3 match the registry
       final case-log entry: #4 9f2c…
       note: a case whose logs were all rewritten, or cut at the end with their run folders, cannot be told from an original: compare the final hash with a copy kept elsewhere
   ```

**Ce qu'il écrit :** rien. Il se contente de lire.

**Comment lire le résultat :** `OK` (code de sortie 0) signifie que le journal de l'affaire, le registre des
éléments, le journal d'audit de chaque exécution et les sorties consignées sont intacts. Les avertissements (par
exemple une exécution encore en cours) sont affichés mais ne font pas échouer la vérification. `--rehash` relit chaque
fichier enregistré ; un fichier inaccessible depuis ce poste est un avertissement. Un fichier qui diffère du registre
est un problème. Un dossier d'exécution que le journal de l'affaire n'annonce pas, ou une exécution terminée
dont la fin y manque, est aussi un problème. Les éléments enregistrés sur un chemin réseau sont nommés, pas ouverts,
sauf si vous ajoutez `--allow-network-paths` : ce chemin a été écrit par la personne qui a créé l'affaire. Ajoutez
`--tsa-ca <fichier de CA>` pour vérifier aussi qui a émis les horodatages ; sans lui, c'est un avertissement. `BROKEN` (code de sortie 3) liste chaque vérification échouée. Le code de sortie 1 signifie que le
dossier n'est pas un dossier d'affaire (pas de `case.json`).

## Tâche 5 : ajouter l'horodatage après un travail hors ligne

1. Hors ligne, lancez l'analyse comme d'habitude, ou avec `--no-timestamp` (ou `RV_NO_TIMESTAMP=1`) pour qu'aucune
   demande ne soit envoyée. Sans `--no-timestamp`, le résumé affiche `timestamp: pending`.
2. Une fois le réseau revenu, horodatez le dossier des journaux de l'exécution :

   ```powershell
   rv-hashinv timestamp rakvor-out\logs\20261125T181941Z-86dd6e
   ```

3. Lisez le résultat : `OK  timestamp 2026-11-25T18:20:10Z by <TSA> covers entry #20`. Utilisez `--tsa-url` pour
   choisir une autre autorité, et `--actor` pour nommer l'expert dans la nouvelle entrée d'audit.
4. Exécutez la tâche 3 sur le même dossier. Elle affiche maintenant la ligne d'horodatage et `TSA signature valid`.

**Ce qu'il écrit :** `timestamp-<SEQ>.tsr` (le jeton RFC 3161) et `timestamp-<SEQ>.json` dans le dossier des
journaux, et l'entrée `timestamp_obtained` dans `audit.jsonl`.

**Comment lire le résultat :** le code de sortie 0 signifie que l'horodatage a été obtenu et consigné. Le code de
sortie 1 signifie que l'autorité n'a pas pu être jointe ; rien n'a changé, réessayez plus tard. Le code de sortie 3
signifie que le journal est absent ou rompu ; aucun horodatage n'est ajouté à un journal dont la chaîne est rompue. L'horodatage prouve à
quel moment le journal existait, pas que les éléments de preuve sont authentiques.

## Autres commandes

| Commande | Ce qu'elle fait |
| --- | --- |
| `rv-hashinv self-test` | Vérifie chaque algorithme d'empreinte avec des valeurs de test publiées. |
| `rv-hashinv update-check` | Indique si une version plus récente est publiée. Elle ne fait que prévenir : rien n'est téléchargé. `RV_NO_UPDATE_CHECK=1` la désactive. |
| `rv-hashinv describe --json` | Affiche la description de l'outil pour RV Hub. Elle ne lit ni n'écrit rien. |

## Codes de sortie

| Code | Signification | Renvoyé par |
| --- | --- | --- |
| 0 | Terminé ; aucune constatation de gravité élevée (commandes de vérification : tout ce qui est vérifié est intact). | toutes les commandes |
| 1 | Erreur d'exécution : entrée introuvable, sortie non inscriptible, journal de l'affaire verrouillé, TSA injoignable (`timestamp` seulement ; `scan` affiche `timestamp: pending` et continue), dossier qui n'est pas une affaire, self-test en échec, ou vérification de mise à jour impossible. | `scan`, `verify-log`, `verify-case`, `timestamp`, `self-test`, `update-check` |
| 2 | Erreur d'utilisation : option inconnue, valeur incorrecte, plus de deux algorithmes, dossier d'une autre affaire. | toutes les commandes (option inconnue) ; `scan` |
| 3 | Au moins une constatation de gravité élevée, un journal rompu ou tronqué, une vérification de l'affaire échouée, ou (pour `update-check`) une version plus récente. | `scan`, `verify-log`, `verify-case`, `timestamp`, `update-check` |
| 130 | Annulé avec Ctrl+C : des rapports partiels sont écrits et l'annulation figure dans le journal d'audit. | `scan` |

## Dossiers de sortie

```mermaid
flowchart TB
    OUT["--out (par défaut rakvor-out)"] --> L["logs/&lt;RUN-ID&gt;/<br/>audit.jsonl · audit.log · hashes.csv<br/>environment.json · timestamp-SEQ.tsr/.json"]
    OUT --> R["reports/&lt;RUN-ID&gt;/<br/>statistics.json/.LANG.html/.LANG.pdf"]
    R --> I["items/NNNNN-nom/<br/>technical · summary · custody"]
    CASE["--case-dir AFFAIRE"] --> CJ["case.json · case-log.jsonl"]
    CASE --> EV["evidence/registry.json · registry.csv"]
    CASE --> RUN["runs/rv-hashinv/&lt;RUN-ID&gt;/<br/>logs/ + reports/"]
```

Sans `--case-dir`, chaque exécution crée `logs/<RUN-ID>/` et `reports/<RUN-ID>/` dans `--out` (par défaut
`.\rakvor-out`, relatif au dossier courant). Avec `--case-dir`, ils vont dans `<AFFAIRE>/runs/rv-hashinv/<RUN-ID>/`.
Conservez le dossier des journaux avec les rapports : c'est la preuve de ce qui a été fait.
