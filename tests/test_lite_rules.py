"""Check the text rules behind LITE, STANDARD and FULL without a project."""

from pathlib import Path
import sys
import time
import unittest

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))
import lite


def full(before, after, resource=False):
    return lite._sensitive_change(before.split("\n"), after.split("\n"), resource)


class Rules(unittest.TestCase):
    def quiet(self, block, resource=False):
        """An edit above or below an unchanged block does not need full review."""
        for before, after in (("old\n%s\nend", "new\n%s\nend"), ("start\n%s\nold", "start\n%s\nnew")):
            with self.subTest(block=block, edit=after):
                self.assertFalse(full(before % block, after % block, resource))

    def loud(self, template, resource=False):
        """Changing the marked target needs full review in either direction."""
        old, new = ("start\n%s\nend" % template.replace("@@", name) for name in ("old", "other"))
        for before, after in ((old, new), (new, old)):
            with self.subTest(template=template, after=after):
                self.assertTrue(full(before, after, resource))

    def separate(self, template):
        """Changing the marked text does not touch the operation beside it."""
        self.assertFalse(full(*("start\n%s\nend" % template.replace("@@", name) for name in ("old", "other"))), template)

    def test_added_operations_need_full_review(self):
        for line in (
                "NSWorkspace.shared.recycle([url])", "NSWorkspace.shared.openApplication(at: url, configuration: c)",
                "let workspace = NSWorkspace.shared", "let board = NSPasteboard.general", "board.clearContents()",
                "board.setString(text, forType: .string)", "FileHandle(forWritingAtPath: path)",
                "try FileHandle(forUpdating: url)", "OutputStream(url: url, append: false)", "NSAppleScript(source: text)",
                "fm.createSymbolicLink(at: a, withDestinationURL: b)", "defaults.removePersistentDomain(forName: name)",
                "CGEvent.tapCreate(tap: t, place: p)", "NSEvent.addGlobalMonitorForEvents(matching: m, handler: h)",
                "SMAppService.mainApp.register()", "[data writeToFile:path atomically:YES];",
                "[manager removeItemAtPath:path error:nil];", "fs.unlinkSync(path)", "fs.rmSync(path, { recursive: true })",
                "fs.rm(path, done)", "await rm(path)", "rimraf(path)", "fs.writeFileSync(path, data)",
                "await fs.promises.writeFile(path, data)", "writeFile(path, data, done)", "fs.appendFileSync(path, data)",
                "fs.createWriteStream(path)", "child_process.exec(command)", "execSync(command)",
                "os.removedirs(path)", "os.rmdir(path)", "os.system(command)", "os.chmod(path, mode)", "chmod(path, 0o777)",
                "shutil.move(a, b)", "shutil.copy2(a, b)", "Path(path).write_text(text)", "Path(path).write_bytes(data)",
                "Path(path).rename(other)", "open(path, 'w')", "open(path, mode=\"ab\")", "Path(path).open('w')",
                "send2trash(path)", "Files.move(a, b)", "Files.copy(a, b)", "Files.writeString(path, text)",
                "file.appendText(text)", "file.outputStream()", "file.renameTo(other)", "File.WriteAllText(path, text)",
                "FileUtils.rm_rf(path)", "clipboard.setPrimaryClip(clip)", "file->delete()", "posix_spawn(&p, a, nil, nil, v, e)",
                "board.setString(\n  text,\n  forType: .string)", "open(\n  path,\n  encoding='utf-8',\n  mode='w')",
                "open(\n  join(\n    root, name\n  ),\n  'w')", "open(path, 'r+')", 'fopen(path, "w")', "try Process.run(tool, arguments: a)",
                'Process.Start("sh", args);', "File.Move(a, b);", "File.Copy(a, b, true);", "new StreamWriter(path)", "new FileWriter(path)",
                "file.copyTo(target)", "NSTask *task;", "[board clearContents];", "[board writeObjects:items];", "FileUtils.rm_rf folder",
                "process.executableURL = tool", 'process.arguments = ["-x"]', 'task.launchPath = @"/bin/sh";',
                "atexit.register(os.remove, path)", "files.forEach(File::delete)", "names.forEach(fs.unlinkSync)"):
            with self.subTest(line=line):
                self.assertTrue(full("a", "a\n" + line))
        for line in ("subprocess.run(command)", "spawn(command)", "fetch(url, { method: 'POST' })",
                     "requests.post(url, data=data)", "AVCaptureSession()", ".onOpenURL { url in open(url) }"):
            with self.subTest(line=line):
                self.assertTrue(lite.REVIEW.search(line))

    def test_similar_names_do_not_need_full_review(self):
        for line in (".font(.system(size: 12))", "photos.remove(at: 0)", "todos.replace(item)", "processor.process(chunk)",
                     "form(data)", "confirm(text)", "open(path)", "open(path, 'r')", "drawer.open()", "statement.setString(1, name)",
                     "NSWorkspace.shared.icon(forFile: path)", "The system (macOS 14) can open (and close) it",
                     "Link(\"Site\", destination: url)", "open(path)\nitems.append('a')", "fragment.arguments = bundle",
                     "matrix.copy(other)", "processRun(item)"):
            with self.subTest(line=line):
                self.assertFalse(full("a", "a\n" + line))

    def test_target_above_the_call_is_part_of_it(self):
        for template in (
                'File(\n  context.cacheDir,\n  "@@",\n).delete()', "try Data(\n  @@.utf8\n).write(to: file)",
                "Path(\n    @@\n).unlink()", "File(folder,\n     @@).delete()", "File(@@)\n  .delete()",
                "base(\n  @@\n)\n  .child(x)\n  .delete()", "root\n  .resolve(@@)\n  .deleteRecursively()",
                "Path(@@) \\\n  .unlink()", "Path(\n  @@).\\\n  unlink()", "files.map {\n  @@\n}.delete()",
                "make(\n  @@) {\n  1\n}.delete()", "items[\n  @@\n].write(to: file)", 'show("""\n@@\n""").write(to: file)',
                '"""\n@@\n""".write(to: file)', "a.b!.c(\n  @@\n)!.delete()", "a?.b(\n  @@\n)?.delete()",
                "p->f(\n  @@\n)->write(x)", "Path(\n  @@\n)\n# note (\n.unlink()", 'Path(\n  "a)",\n  @@\n).unlink()',
                "File(// c (\n  @@\n).delete()", "File(\n  /* ( */\n  @@\n).delete()"):
            self.loud(template)
        for block in ('File(\n  context.cacheDir,\n  "old.tmp",\n).delete()', "Path(root / name).unlink()",
                      "(root / name).write_bytes(data)", "try manager\n  .removeItem(at: file)",
                      "Button(title) { remove() }\n  .onTapGesture { try? manager.removeItem(at: file) }"):
            self.quiet(block)
        # The start of a very long expression stays uncertain.
        self.assertTrue(full("File(\n" + "x,\n" * 50 + ").delete()\nold", "File(\n" + "x,\n" * 50 + ").delete()\nnew"))

    def test_a_function_passed_by_name_keeps_its_arguments(self):
        for template in (
                "pool.submit(\n  shutil.rmtree,\n  @@,\n)", "pool.submit(shutil.rmtree,\n            @@)",
                "Thread(\n  args=(@@,),\n  target=shutil.rmtree,\n).start()", "self.addCleanup(\n  os.remove,\n  @@)",
                "listOf(\n  @@\n).forEach(File::deleteRecursively)", "urls(@@)\n  .forEach(manager.removeItem)",
                "[self performSelector:@selector(openURL:)\n           withObject:@@];", "config.openURL =\n  @@",
                'run([\n  "codesign",\n  "--sign",\n  @@,\n])', 'run([\n  @@,\n  "codesign",\n])'):
            self.loud(template)
        for block in ("pool.submit(shutil.rmtree, path)", "run(action: openURL)", 'names = [\n  "removeItem",\n  "trashItem",\n]'):
            self.quiet(block)

    def test_indirect_calls_across_comments_and_handler_bodies(self):
        self.loud("pool.submit(\n    # old files only;\n    shutil.rmtree,\n    @@,\n)")
        self.loud("pool.submit(\n" + "    # note\n" * 42 + "    shutil.rmtree,\n    @@,\n)")
        self.loud('with (\n    open(file, "w") as target,\n):\n    json.dump(@@, target)')
        self.loud("File(\n  @@\n).let {\n it.delete()\n}")
        self.loud("files(\n  @@\n).forEach {\n try? manager.removeItem(at: $0)\n}")
        self.separate("files(path).forEach {\n try? manager.removeItem(at: $0)\n}\n@@()")
        self.separate('with (\n    open(file, "w") as target,\n):\n    json.dump(data, target)\n@@()')

    def test_a_block_that_handles_the_values_above_it(self):
        for template in (
                "[cacheURL, @@]\n  .forEach { try? manager.removeItem(at: $0) }",
                "urls\n  .filter { $0.name == @@ }\n  .forEach { try? manager.removeItem(at: $0) }",
                "File(\n  folder,\n  @@,\n).let { it.delete() }", "Intent(action).apply {\n  data = @@\n}.also { startActivity(it) }",
                "fs.readdirSync(@@)\n  .forEach((f) => fs.unlinkSync(f));", "file.outputStream().use { out ->\n  @@.copyTo(out)\n}",
                'migrator.registerMigration("v2") { db in\n  try db.execute(sql: @@)\n}',
                'with open(path, "w") as f:\n    json.dump(@@, f)', 'with open(path, "w") as f:\n# note\n    json.dump(@@, f)', 'with open(\n    path,\n    "w",\n) as f:\n    first()\n\n    json.dump(@@, f)'):
            self.loud(template)
        for template in ("if (File(path).delete()) {\n  @@()\n}", "func migrate() {\n  @@()\n}", "void migrate(Store s) {\n  @@();\n}",
                         "class KeychainStore: Store {\n  let @@ = 1\n}", "case .migrating:\n  @@()", "if let keychain = store {\n  @@()\n}",
                         'with open(path, "w") as f:\n    dump(f)\n@@()', "VStack {\n  @@\n}\n.onTapGesture { openURL(link) }"):
            self.separate(template)

    def test_value_or_command_after_the_name_is_part_of_it(self):
        for template in (
                "UIPasteboard.general.string =\n  @@", "UIPasteboard.general.string = flag\n  ? @@\n  : other",
                "UIPasteboard.general.string = make(\n  @@)", "UIPasteboard.general\n  .setItems(\n  @@)",
                "static let schemaVersion =\n  @@", 'UIPasteboard.general.string = """\n  @@\n  """',
                "UIPasteboard.general.string = items.map { item in\n  item.@@\n}.joined()",
                "UIPasteboard.general.string = if flag {\n  @@\n} else {\n  other\n}", "static let schemaVersion: Int = {\n  @@\n}()",
                'ENTITLEMENTS = {\n  "sandbox": @@,\n}', 'keychain["token"] =\n  @@', "migrations += [\n  @@,\n]",
                "let migrations: [(Database) throws -> Void] = [\n  @@,\n]", "keychainKey: string | null =\n  @@",
                "schemaVersion: beta\n  ? @@\n  : 3", "migrations: [\n  @@,\n]", "schemaVersion:\n  @@",
                "Runtime.getRuntime().\n  exec(@@)", "Runtime.getRuntime()!!\n  .exec(@@)",
                "static let schemaVersion: Int =\n  @@",
                "Runtime.getRuntime()\n  .exec(@@)", "Runtime.getRuntime().exec(\n  @@)", "NSWorkspace.shared\n  .open(@@)",
                "FileHandle(\n  forWritingAtPath:\n    @@)", "FileHandle(forWritingTo: base\n  .child(@@))",
                'open(\n  @@, "w")', 'open(\n  # see (a\n  @@,\n  # note\n  "w")', "files.removeItem // note\n(@@)", '(getattr(shutil, "rmtree"))\n(@@)',
                "let remove = files.removeItem; remove(@@)"):
            self.loud(template)
        for block in ("let schemaVersion: Int = 3", "let migrated = change(a)\n  .first", "x = migrated ? a : b < (c",
                      'Button("Go") { openURL(url) }\n  .padding(3)', "NSWorkspace.shared\n  .open(url)"):
            self.quiet(block)

    def test_objective_c_messages(self):
        for template in (
                "[data writeToFile:@@\n  atomically:YES];", "[data writeToFile:\n  @@ atomically:YES];",
                "[manager removeItemAtPath:path\n  error:@@];", "[self\n  migrateFrom:\n  @@];",
                "[[NSData dataWithBytes:\n  @@] writeToFile:path atomically:YES];",
                "[[UIPasteboard generalPasteboard]\n  setString:@@];", "[UIPasteboard generalPasteboard].string =\n  @@;",
                "[keychain setObject:secret\n            forKey:@@];", "[[NSWorkspace sharedWorkspace]\n  openURL:@@];"):
            self.loud(template)
        for block in ("[data writeToFile:path\n     atomically:YES];",
                      '[[NSWorkspace sharedWorkspace] openURL:[NSURL URLWithString:@"https://example.org/a"]];',
                      "+ (void)migrateLoginItemIfNeeded:(NSBundle *)bundle;", "- (void)openURL:(NSURL *)url\n{",
                      "migrationDestination:(id<Storage>)migrationDestination NS_DESIGNATED_INITIALIZER;"):
            self.quiet(block)

    def test_names_without_a_call_and_whole_comments(self):
        for block in ("@Environment(\\.openURL) private var openURL", "@Environment(\\.openURL)\nprivate var openURL",
                      ".onOpenURL { url in\n  go(url)\n}", "from shutil import rmtree", "import kotlin.io.path.writeText",
                      "/// `CGRequestScreenCaptureAccess` is the documented\n/// way (see below", "# rmtree(folder is safe",
                      "// Passed back to ScreenCaptureKit (some routes).\n// next (",
                      '("Migration", "Verified" if tokens.get("done") else "Pending")])', '"migration": ("critical", "Check (all)", []),'):
            self.quiet(block)
        for template in ("removeItem\n(@@)", "let f = shutil.rmtree\n(@@)", "FileUtils.rmtree @@,\n  true",
                         "// ${removeItem(\n@@)}", "# {rmtree(\n@@)}", "#define DROP rmtree(\n@@)"):
            self.loud(template)

    def test_comments_do_not_separate_an_expression(self):
        for template in (
                'File(folder, @@)\n  /* stale */\n  .delete()', "File(folder, @@)\n  /*\n   * stale\n   */\n  .delete()",
                "Runtime.getRuntime()\n  /* shell */\n  .exec(@@)", "UIPasteboard.general.string =\n  /* plain */\n  @@",
                "Runtime.getRuntime() /* shell */\n  .exec(@@)", "Path(\n  CACHE / @@,\n  str(size // 2),\n).unlink()",
                "(\n  base / @@ /\n  str(n // 1000)\n).write_text(data)"):
            self.loud(template)
        # The scanner refuses comments and texts that it cannot follow to their other end.
        long = "x,\n" * 45
        for template in (
                "File(folder, @@)\n  /*\n   * stale\n  /* one\n     two */\n   */\n  .delete()",
                "File(folder, @@)\n  /*\n  stale\n  /* one\n     two */\n  */\n  .delete()",
                "File(folder, @@) /* one\n  two */\n  .delete()", "File(folder, @@)\n/* one\n  two */ .child(x)\n  .delete()",
                "Runtime.getRuntime()/* x */.exec(\n  @@)", "x = File(@@) // see `a\n  .delete()", "Path(@@). # it's (\n  unlink()",
                "File(\n  @@) // it's old (\n  .delete()", "run([\n  shutil.rmtree\n])\n(@@)", "items[\n%s@@\n].delete()" % long,
                'UIPasteboard.general.string = """\n%s@@\n"""' % long, '"""\n@@\n%s""".write(to: file)' % long,
                "UIPasteboard.general.string = [\n%s@@\n]" % long):
            self.loud(template)
        for block in ("/* removeItem clears the folder */", "/**\n * Calls removeItem for each file (see below.\n */\nfunc clear()",
                      "file.delete()\n/** Returns the size. */\nfunc size()", "(\n  Path(root)\n  / name\n).write_text(data)"):
            self.quiet(block)

    def test_switching_code_on_or_off_needs_full_review(self):
        call = "\nremoveItem(at: url)\n"
        for before, after in (("a\n/*" + call + "*/\nb", "a" + call + "b"), ('a\n"""' + call + '"""\nb', "a" + call + "b"),
                              ("#if 0" + call + "#endif", "#if 1" + call + "#endif"), ("#if DEBUG" + call + "#endif", call),
                              ("/*\na\n*/" + call, "/*\na" + call + "*/")):
            for old, new in ((before, after), (after, before)):
                with self.subTest(old=old, new=new):
                    self.assertTrue(full(old, new))
        for before, after in ((call, "/**\n * Clears it.\n */" + call), ('"""Old text\nmore\n"""' + call, '"""New text\nmore\n"""' + call),
                              (call, call + "#if DEBUG\nlog()\n#else\nskip()\n#endif"), (call + 'glob("a")', call + 'glob("src/*")'),
                              ("# if a" + call, "# if b" + call)):
            with self.subTest(before=before, after=after):
                self.assertFalse(full(before, after))

    def test_literals_and_operators_do_not_hide_the_end(self):
        for block in ("process.stdout.write('done\\n')", "stream.write(b'abc')", 'stream.write("%s\\n" % name)',
                      "stream.truncate(16 * 1024 * 1024 + 1)", "os.chmod(path, READ | WRITE)", "stream.write(a / b)",
                      'Text(UIPasteboard.general.string ?? "").padding()', "migrate<Item>(a)"):
            self.quiet(block)
        for template in ("stream.write('\\')',\n@@)", "stream.write(%q( ) ),\n@@)",
                         "stream.write(return / )/,\n@@)", "stream.write(a */ ),\n@@)", "stream.write(a %( ) ),\n@@)",
                         "stream.write(r'\\', ')',\n@@)", "stream.write('a\\'),\n@@)"):
            self.loud(template)

    def test_documents_keep_unchanged_commands(self):
        for block in ("Run `rm -rf build` (nothing else is lost).", "```sh\nrm -rf build && make (all)\n```",
                      "Signed with `codesign` (macOS only).", "```python\nrmtree(\n  folder)\n```", "Call `trashItem(at:)` (see",
                      "| Tool | Use |\n|---|---|\n| codesign | signs |"):
            self.quiet(block, True)
        for template in ("rm -rf @@", "rmtree(\n  @@)", "codesign -f @@", "rm -rf \\\n  @@",
                         'find @@ -name "*.o" \\\n  -exec rm -rf {} +', "git ls-files -o @@ |\n  xargs rm -rf",
                         "cd @@ &&\n  rm -rf build", "codesign -f app &&\n  mv app @@"):
            self.loud(template, True)
        self.assertTrue(full("DROP TABLE users\nold", "DROP TABLE users\nnew", True))
        self.assertTrue(full("a", "a\nrm -rf build", True))

    def test_long_lines_stay_fast(self):
        start = time.process_time()
        for line in ("a." * 1900 + "delete()", "migrat " * 580, "open(x, " * 480, "`${a.b}" * 500 + "`.delete()", "//" + " {" * 1900,
                     "\n".join(["x(1).delete(); " * 270] * 10), "\n".join(["root"] + ["  .child(a)"] * 38 + ["  .delete()"]) * 60):
            full(line + "\nold", line + "\nnew")
        for text in ("open(" + " " * 20000, "open(" + "\n" * 20000, "open(" * 4000, "/*" * 10000):
            lite.DANGER.search(text)
            full(text[:4000], "a")
        self.assertLess(time.process_time() - start, 20)


if __name__ == "__main__":
    unittest.main()
