# Part Import

[← Back to the overview](../README.md)

Brings a goBILDA, REV Robotics, AndyMark, Offset Robotics, Plex Robotics or
Studica part into your design: **paste
the link of the part's page** (or type its SKU) and its STEP model is found,
downloaded, unzipped and imported as a component of its own. No more
downloading, unzipping and **Insert → Insert Mesh / Upload** by hand.

![A part arriving in the design](img/hero_partimport.png)

**Where to find it:** **FTC ToolKit ▾ → Part Import**.

![Copy the link, paste it in Part Import, the part is in your design](img/partimport_steps.png)

## Step by step

1. On the maker's website, open the part's page and copy its address from
   the browser's address bar, for example
   `https://www.gobilda.com/1120-series-u-channel-1-hole-48mm-length/`.
2. In Fusion, open **Part Import** and paste the link into **Link or SKU**.
   The part is looked up at once: the box at the bottom shows its name, the
   maker and its SKU.
   The window has just two boxes: **Link or SKU**, and **Save parts in**,
   the folder downloaded parts are kept in.
3. If the page has several models (a gear in all its sizes, the parts of a
   kit), pick the one you want in **Model**. A link to one of the page's
   options (AndyMark's `?variant=` links) picks that one for you.
4. Press **Import**. The part appears at the origin of the active
   component, named after the part with its SKU, for example
   `1120-0001-0048 1120 Series U-Channel`, so the [Buy List](buy-list.md)
   counts it. Move it into place with **Move/Copy** or a **Joint**.

You can type the **SKU** instead of the link: `1120-0001-0048` (goBILDA),
`REV-41-1300` (REV Robotics), `am-4630` (AndyMark), `HEXH-HEX-007-05`
(Offset Robotics) or `PLX-07-0002-0300` (Plex Robotics). The maker is recognised from the SKU. A SKU of another
shape is looked up when you press **Import**; if it isn't recognised, paste
the link of the part's page instead.

## Which sites work

| Maker | Link | SKU |
|---|---|---|
| **goBILDA** | any product page | yes, e.g. `1120-0001-0048` |
| **REV Robotics** | any product page | yes, e.g. `REV-41-1300` |
| **AndyMark** | any product page, `?variant=` links too | yes, e.g. `am-4630` |
| **Offset Robotics** | any product page (the STEP files of its **Downloads** tab) | yes, e.g. `HEXH-HEX-007-05` |
| **Plex Robotics** | any product page: its own parts (files on Google Drive) and the goBILDA, REV, Offset, Swyft, ... parts it sells. A page with no STEP link but a maker's SKU (goBILDA, REV, AndyMark, Offset) is looked up on the maker's site | yes, its own, e.g. `PLX-07-0002-0300` |
| **Studica** | any product page, through your browser (see below) | no, paste the link |
| **Other sites** | if the page links its STEP file (or a ZIP with one) | no, paste the link |

What the tool does with a link: it reads the page, finds the links to STEP
files (`.step`, `.stp`) or ZIPs with STEP files in them, and downloads the
one for this part. A ZIP is unzipped, ZIPs inside it too, and the STEP
file named after the part (else the biggest one, the whole assembly) is
imported.

## Offset Robotics: sign in once, in Part Import

Offset Robotics gives its CAD files only to people signed in to an
offsetrobotics.com account (a free one). When you paste an Offset part (or
a Plex page that links Offset's file), two more boxes appear: **Offset
e-mail** and **Offset password**.

1. Type your Offset account's e-mail and password, then press **Import**.
   The add-in signs in with the site's own sign-in form, downloads the file
   into your parts library and imports it. No browser, no Save window.
2. From then on the add-in **stays signed in** (like a browser's "Remember
   me"): the boxes no longer show, and Offset parts import at once.

The password is used once, to sign in, and is never saved: the add-in
keeps only the site's sign-in cookie, in your own user folder (not in the
parts library you may share). If the sign-in runs out, the boxes show
again.

* **Signed up with Google or Microsoft?** Your account has no password:
  set one on offsetrobotics.com with **Forgot password**, or leave the
  password empty (see below).
* **Leave the password empty** and the file opens in your browser instead:
  sign in there if it asks; as soon as the file is in your **Downloads**
  folder it is moved into the parts library and imported. If your browser
  asks where to save each file, choose Downloads (or turn that question
  off in the browser's settings).

The parts are under Offset's CAD licence (CC BY-NC-SA 4.0): free for FTC
teams and schools.

## Studica and Google Drive folders: you click the file

Studica's sites (studica.co, studica.com, studica.ca) let only web
browsers in: they show programs a "checking your browser" page, so no
add-in can read them or download from them. Some Plex parts (Swyft kits)
keep their CAD in a Google Drive folder. For those:

1. Paste the link and press **Import**.
2. The page (or the Drive folder) opens in your browser. Click its STEP
   (CAD) download there.
3. The first STEP or ZIP file that lands in your **Downloads** folder after
   that is moved into the parts library (it doesn't stay in Downloads) and
   imported. The tool waits up to 10 minutes. If your browser asks where to
   save, choose Downloads.

## Whose models these are

The models are the makers' own, downloaded from their websites, and stay
under each maker's terms (Offset Robotics': CC BY-NC-SA 4.0, no commercial
use). FTC Toolkit's MIT licence covers only the add-in, not the models.
Using them for your own robot is what they are published for; check the
maker's terms before sharing or selling them.

## The parts library

Every part downloaded is kept on your computer, in **Documents → FTC
Parts**, one folder per maker and SKU (for example
`FTC Parts/goBILDA/1120-0001-0048`). The next time you import the same part,
by link or SKU, it comes from there (a goBILDA or REV file found on a Plex
page goes in the goBILDA or REV folder): **at once and without the internet**.
Share the folder with your team (a shared drive works) and everyone imports
from the same library. Change the folder in **Save parts in**.

## A file you downloaded yourself

Some models are only on another site (Onshape, GrabCAD). Download the
`.step`, `.stp` or `.zip` file yourself, then paste **its path on your
computer** into **Link or SKU** (on Windows: Shift + right-click the file →
*Copy as path*; on a Mac: right-click → hold Option → *Copy as Pathname*) and
press **Import**. A ZIP is unzipped and the STEP model in it is imported.

## The settings

| Setting | What it does |
|---|---|
| **Link or SKU** | The address of the part's page, its SKU, or the path of a STEP or ZIP file on your computer. A link or a whole SKU is looked up as soon as you paste it. |
| **Model** | Shown only when the page has several models: the one to import. |
| **Offset e-mail**, **Offset password** | Shown only for Offset Robotics parts while the add-in isn't signed in to Offset: sign in once (the password is never saved). |
| **Save parts in** | The folder downloaded parts are kept in (the parts library). The tool remembers it. |

## When it doesn't work

* **"has no part ..."**: the SKU isn't on the maker's site. Check it, or
  paste the link of the part's page instead.
* **"No STEP model was found on the page"**: the page has no link to a STEP
  file, or only to Onshape. Download the model by hand and paste the path
  of the file (see above).
* **"Could not reach ..."**: no internet, or a firewall (school networks)
  blocks the site. Parts already in the library still import.
* **The link gave a web page, not a STEP model**: the site wants you to
  sign in first. Download the file in your browser and paste its path.
* **Through the browser, nothing is imported**: the file didn't reach your
  Downloads folder within 10 minutes (or your browser saves downloads
  elsewhere). Paste the path of the downloaded file into **Link or SKU** and
  press **Import**.
* Big models (motors, kits) can take a few seconds to download and import.
