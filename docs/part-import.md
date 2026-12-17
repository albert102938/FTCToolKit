# Part Import

[← Back to the overview](../README.md)

Brings a goBILDA, REV Robotics or AndyMark part into your design: **paste
the link of the part's page** (or type its SKU) and its STEP model is found,
downloaded, unzipped and imported as a component of its own. No more
downloading, unzipping and **Insert → Insert Mesh / Upload** by hand.

![A part arriving in the design](img/hero_partimport.png)

**Where to find it:** **FTC ToolKit ▾ → Part Import**.

## Step by step

1. On the maker's website, open the part's page and copy its address from
   the browser's address bar, for example
   `https://www.gobilda.com/1120-series-u-channel-1-hole-48mm-length/`.
2. In Fusion, open **Part Import** and paste the link into **Link or SKU**.
   The part is looked up at once: the box at the bottom shows its name, the
   maker and its SKU.
3. If the page has several models (a gear in all its sizes, the parts of a
   kit), pick the one you want in **Model**. A link to one of the page's
   options (AndyMark's `?variant=` links) picks that one for you.
4. Press **Import**. The part appears at the origin of the active
   component, named after the part. Move it into place with **Move/Copy**
   or a **Joint**.

You can type the **SKU** instead of the link: `1120-0001-0048` (goBILDA),
`REV-41-1300` (REV Robotics) or `am-4630` (AndyMark). The maker is
recognised from the SKU; if it isn't, choose it in **Maker** and click
**Find the part**.

## Which sites work

| Maker | Link | SKU |
|---|---|---|
| **goBILDA** | any product page | yes, e.g. `1120-0001-0048` |
| **REV Robotics** | any product page | yes, e.g. `REV-41-1300` |
| **AndyMark** | any product page, `?variant=` links too | yes, e.g. `am-4630` |
| **Other sites** (Offset Robotics and others) | if the page links its STEP file (or a ZIP with one) | no, paste the link |

What the tool does with a link: it reads the page, finds the links to STEP
files (`.step`, `.stp`) or ZIPs with STEP files in them, and downloads the
one for this part. A ZIP is unzipped, ZIPs inside it too, and the STEP
file named after the part (else the biggest one, the whole assembly) is
imported.

## The parts library

Every part downloaded is kept on your computer, in **Documents → FTC
Parts**, one folder per maker and SKU (for example
`FTC Parts/goBILDA/1120-0001-0048`). The next time you import the same part,
by link or SKU, it comes from there: **at once and without the internet**.
Share the folder with your team (a shared drive works) and everyone imports
from the same library. Change the folder in **Parts library**.

## A file you downloaded yourself

Some pages only offer the model after you sign in, or on another site
(Onshape, GrabCAD). Download it yourself, then click **Import a file...**
and pick the `.step`, `.stp` or `.zip` file: a ZIP is unzipped and the STEP
model in it is imported.

## The settings

| Setting | What it does |
|---|---|
| **Link or SKU** | The address of the part's page, or its SKU. |
| **Maker** | Whose SKU it is. *From the link or SKU* works for links and for goBILDA, REV and AndyMark SKUs. |
| **Find the part** | Looks the part up (done by itself when you paste a link or a whole SKU). |
| **Model** | Shown when the page has several models: the one to import. |
| **Open the part's page** | Opens the page in your browser. |
| **Import a file...** | Imports a STEP or ZIP file from your computer instead. |
| **Parts library** | The folder downloaded parts are kept in. The tool remembers it. |

## When it doesn't work

* **"has no part ..."**: the SKU isn't on the maker's site. Check it, or
  paste the link of the part's page instead.
* **"No STEP model was found on the page"**: the page has no link to a STEP
  file, or only to Onshape. Download the model by hand and use **Import a
  file...**.
* **"Could not reach ..."**: no internet, or a firewall (school networks)
  blocks the site. Parts already in the library still import.
* **The link gave a web page, not a STEP model**: the site wants you to
  sign in first. Download by hand and use **Import a file...**.
* Big models (motors, kits) can take a few seconds to download and import.
