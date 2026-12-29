"""Private Swing Lab intake. Requires AWS CLI v2 for --upload."""
import argparse, hashlib, json, os, pathlib, subprocess, tempfile, zipfile
from collections import Counter

def inventory(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Expected a real directory")
    rows = []
    def fail(error):
        raise error
    for base, dirs, files in os.walk(root, onerror=fail):
        for name in dirs + files:
            p = pathlib.Path(base) / name
            if p.is_symlink():
                raise ValueError("Remove symlinks before intake")
        for name in files:
            if name == ".DS_Store" or name.startswith("._"):
                continue
            p = pathlib.Path(base) / name
            if not p.is_file():
                raise ValueError("Unexpected special file")
            h = hashlib.sha256()
            with p.open("rb") as stream:
                for block in iter(lambda: stream.read(4194304), b""):
                    h.update(block)
            row = dict(path=p.relative_to(root).as_posix(), size=p.stat().st_size,
                       sha256=h.hexdigest())
            if p.suffix.lower() == ".zip":
                with zipfile.ZipFile(p) as z:
                    if sum(i.file_size for i in z.infolist()) > 100 * 1024**3:
                        raise ValueError("Review ZIP expansion over 100 GiB")
                    if z.testzip() is not None:
                        raise ValueError("ZIP CRC failed")
                    row["members"] = len(z.infolist())
            rows.append(row)
    if not rows or not any(r["size"] for r in rows):
        raise ValueError("No data")
    return sorted(rows, key=lambda r:r["path"])

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=pathlib.Path)
    parser.add_argument("--manifest", type=pathlib.Path,
                        help="Write a new private inventory outside the checkout")
    parser.add_argument("--upload", metavar="BUCKET")
    args = parser.parse_args()
    root = args.folder.absolute()
    rows = inventory(root)
    data = json.dumps(rows, sort_keys=True).encode()
    batch = hashlib.sha256(data).hexdigest()
    print(len(rows), "files,", sum(r["size"] for r in rows), "bytes",
          Counter(pathlib.Path(r["path"]).suffix.lower() for r in rows))
    print("Batch", batch)
    if args.manifest:
        target = args.manifest.resolve()
        if any(d in target.parents for d in (root.resolve(), pathlib.Path(__file__).resolve().parent)):
            parser.error("Save the manifest outside source data and checkout")
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(data)
    if not args.upload:
        return
    aws = ["aws","--region","us-west-2","--no-cli-pager"]
    def query(*cmd):
        return json.loads(subprocess.check_output(aws + list(cmd) + ["--output","json"]))
    b = args.upload
    owner = query("sts","get-caller-identity")["Account"]
    flags = query("s3api","get-public-access-block","--bucket",b,
                  "--expected-bucket-owner",owner)["PublicAccessBlockConfiguration"]
    if len(flags)!=4 or not all(flags.values()):
        raise ValueError("Public access not fully blocked")
    prefix = "raw/golfswing/" + batch + "/"
    dest = "s3://" + b + "/"
    subprocess.run(aws+["s3","sync",str(root),dest+prefix,"--no-follow-symlinks",
                        "--exclude",".DS_Store","--exclude","*/.DS_Store","--exclude","._*","--exclude","*/._*",
                        "--checksum-algorithm","SHA256","--only-show-errors"],check=True)
    remote = query("s3api","list-objects-v2","--bucket",b,"--prefix",prefix)
    if {o["Key"]:o["Size"] for o in remote.get("Contents",[])} != {
            prefix+r["path"]:r["size"] for r in rows} or inventory(root)!=rows:
        raise ValueError("Inventory mismatch, no completion manifest published")
    with tempfile.NamedTemporaryFile() as tmp:
        tmp.write(data)
        tmp.flush()
        subprocess.run(aws+["s3","cp",tmp.name,dest+"intake/"+batch+".json",
                            "--checksum-algorithm","SHA256"],check=True)
    print("Uploaded and checked names and sizes",batch)

if __name__ == "__main__":
    main()
