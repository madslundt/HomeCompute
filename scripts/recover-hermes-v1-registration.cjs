#!/usr/bin/env node
// Complete the exact pending create after its native archive has been restored.

const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const root = path.dirname(__dirname);
const home = os.homedir();
const name = "hermes-personal-v2";
const gateway = "nemoclaw";
const sandboxId = "e8d53613-d87b-4b86-b24f-43499015eed6";
const container = "448ecde4064432d25c654e1e81b1a3464c44c8c5095176c3fac8cac1a01c5d4d";
const image = "sha256:7960b7166e80786cf6a8bc9e250c7c4cd7fb8dfc4cf785875c4a8f0455693ba6";
const generation = "ac783f95-b560-4e09-9cf4-f40ccb60fe48";
const attempt = "d2b74754ce75df103adc6fa076023d202b270dc183221c4843b01f9eb5c2ac";
const build = "7219dcdf464dde581cd7187f995c5f0385d8db92";
const upstream = "2e0157dd930767521e3f9ed1a7f61a7b59a0576d";
const vendor = path.join(home, ".nemoclaw/source");
const work = path.join(home, ".local/state/hermes-v1-state-proof.VIRTgK");

function command(program, args) {
  return execFileSync(program, args, { encoding: "utf8", timeout: 30000, stdio: ["ignore", "pipe", "pipe"] }).trim();
}

function readPrivate(filename) {
  const file = path.join(work, filename);
  const info = fs.lstatSync(file);
  assert(info.isFile() && info.nlink === 1 && info.uid === process.getuid() &&
    (info.mode & 0o777) === 0o600, "Protected recovery evidence required.");
  return fs.readFileSync(file, "utf8");
}

function main() {
  const args = process.argv.slice(2);
  assert(args.length === 0 || (args.length === 2 && args[0] === "--apply" && /^[a-f0-9]{64}$/.test(args[1])),
    "Use the empty plan invocation or --apply with its exact digest.");
  const revision = command("git", ["-C", root, "rev-parse", "HEAD"]);
  command("git", ["-C", root, "merge-base", "--is-ancestor", revision, "origin/master"]);
  assert(!command("git", ["-C", root, "status", "--porcelain"]), "Clean published recovery source required.");
  assert.equal(command("git", ["-C", vendor, "rev-parse", "HEAD"]),
    "b7dcc9bb76197fb28ec673867c35974ac799eb15", "Qualified installed NemoClaw required.");
  const directory = fs.lstatSync(work);
  assert(directory.isDirectory() && directory.uid === process.getuid() &&
    (directory.mode & 0o777) === 0o700 && fs.realpathSync(work) === work, "Protected recovery directory required.");
  assert.deepEqual(JSON.parse(readPrivate("restore-native.log").trim().split("\n").at(-1)),
    { success: true, restoredDirs: ["."], failedDirs: [], restoredFiles: [], failedFiles: [] });
  assert.deepEqual(JSON.parse(readPrivate("profile-fingerprints.json")),
    JSON.parse(readPrivate("replacement-fingerprints.json")));
  const inference = readPrivate("inference-after.log").split("\n").find(line => line.startsWith("{"));
  assert.deepEqual(JSON.parse(inference), { authenticated_inference: true, model: "automation-moe" });

  const registry = require(path.join(vendor, "dist/lib/state/registry.js"));
  const { qualifyPendingSandboxCreateReservation } =
    require(path.join(vendor, "dist/lib/state/registry/route-reservation.js"));
  const { normalizeInferenceSelection } = require(path.join(vendor, "dist/lib/inference/selection.js"));
  const { fingerprintSandboxLiveIdentity } =
    require(path.join(vendor, "dist/lib/onboard/sandbox-recreate-transaction.js"));

  const pending = registry.getSandbox(name);
  const checkpoint = pending?.pendingCreateIdentity;
  assert(pending?.pendingRouteReservation === true && pending.agent === "hermes" &&
    pending.provider === "compatible-endpoint" && pending.model === "automation-moe" &&
    checkpoint?.gatewayName === gateway && checkpoint.gatewayPort === 8080 &&
    checkpoint.lifecycleGeneration === generation && checkpoint.createAttemptNonce === attempt &&
    checkpoint.route === "none", "Exact owner create reservation required.");
  const live = command("openshell", ["-g", gateway, "sandbox", "get", name]);
  assert.equal(fingerprintSandboxLiveIdentity(live), checkpoint.sandboxIdentityFingerprint,
    "OpenShell live identity differs from the verified create.");
  assert.equal(command("docker", ["inspect", "--format", "{{.Name}} {{.Image}} {{.State.Running}}", container]),
    "/openshell-default--" + name + "-" + sandboxId + " " + image + " true",
    "Exact running replacement and qualified image required.");
  const stamp = JSON.parse(command("docker", ["exec", container, "cat", "/opt/hermes/install-stamp.json"]));
  assert(stamp.baseVersion === "1.0.0" && stamp.commit === upstream, "Qualified Hermes payload required.");

  const builtRelease = path.join(home, ".local/share/homecompute/releases", build);
  assert.equal(command("git", ["-C", builtRelease, "rev-parse", "HEAD"]), build);
  assert(!command("git", ["-C", builtRelease, "status", "--porcelain"]));
  const { pendingCreateIdentity, pendingRouteReservation, reservationSessionId, ...entry } = pending;
  const reservation = qualifyPendingSandboxCreateReservation({
    sandboxName: name, gatewayName: gateway, sessionId: reservationSessionId,
    selection: normalizeInferenceSelection(pending),
  }, pending);
  const desired = {
    ...entry, agentVersion: "1.0.0", imageTag: image,
    fromDockerfile: path.join(builtRelease, "deploy/hermes/Dockerfile.v1"),
  };
  const digest = createHash("sha256").update(JSON.stringify({ revision, pending, desired })).digest("hex");
  if (args.length) {
    assert.equal(args[1], digest, "Reviewed recovery plan changed.");
    fs.writeFileSync(path.join(work, "registry-pending.before.json"), JSON.stringify(pending) + "\n",
      { flag: "wx", mode: 0o600 });
    const registered = registry.registerSandbox(desired, undefined, { verifiedCreate: { reservation, checkpoint } });
    assert(registered.agentVersion === "1.0.0" && !registered.pendingRouteReservation);
  }
  console.log(JSON.stringify({ sandbox: name, version: "1.0.0", applied: args.length > 0, digest }));
}

try {
  main();
} catch (error) {
  console.error(error.code === "ERR_ASSERTION" ? String(error.message).split("\n")[0]
    : "Hermes registration recovery refused. Inspect the protected recovery evidence.");
  process.exitCode = 1;
}
