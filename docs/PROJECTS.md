# CleanNetwork Projects

CleanNetwork Projects creates a SwiftUI starter, plans a Users migration, and helps a coding agent maintain an iOS app or library that already uses CleanNetwork. The starter and migration profile use iOSCleanNetwork 1.0.4. Feature and bug work follows the SDK version and architecture in the consumer checkout. Android endpoint integration is also available through the bundled Android guide.

Watch the [walkthrough of project creation and Users migration](https://github.com/alegelos/CleanNetworkPlugin/blob/main/docs/media/projects-demo.mp4).

## Install in Claude

Follow the [Claude marketplace instructions](PROJECTS_CLAUDE.md) to install
`cleannetwork-projects@cleannetwork-tools` from `alegelos/CleanNetworkPlugin`.
Start a new Claude Code session and run `/cleannetwork-projects:ios-projects`.
Use `/cleannetwork-projects:ub-mode` to request the optional test-driven workflow.

## Work on an existing CleanNetwork project

Open the consumer checkout in Claude Code or Codex. In Codex, select `$cleannetwork-projects:ios-projects`.

| Task | Example request |
| --- | --- |
| Add a feature | “Add a name filter to the Users screen. Search the loaded users as I type, ignore case and accents, and keep their original order.” |
| Fix a bug | “After I refresh the Users screen twice, each user appears twice. Reproduce it, fix it, and verify that a failed refresh still keeps the previous list.” |

The agent follows a nearby feature through the affected targets, implements the change and runs the project's tests. For a network feature, provide the endpoint contract so the agent can wire it into the existing provider and session. Both maintenance workflows run in the checkout and need no connection to the Projects MCP.

For test-driven work, explicitly select `$cleannetwork-projects:ub-mode` alongside the project skill. It is an optional adaptation of Robert C. Martin’s [ub-mode](https://github.com/unclebob/ub-mode), bundled with its MIT notice. The external quality tools mentioned in the skill are separate installations.

## Try it locally

From a checkout of this repository, with Python 3.10+ and Xcode with Swift 6.2+, generate a preview. The JSON lists the destination, status and checksum of each planned file. A new file also includes its complete contents.

```sh
python3 -m project_tools.cli --root /tmp/UserDemo new UserDemo com.example.UserDemo
python3 -m project_tools.cli --root /tmp/UserDemo --apply new UserDemo com.example.UserDemo
open /tmp/UserDemo/UserDemo.xcodeproj
```

Run the shared UserDemo scheme on an iOS simulator. Its default configuration uses a local fixture. The generated README documents connecting an actual HTTPS API with the same contract.

For an existing app, use its actual module, resolved SDK version, test target directory and view-model path. For example:

```sh
python3 -m project_tools.cli --root /path/to/Catalog adopt \
  --app-module Catalog --domain-dir Catalog/Domain --data-dir Catalog/Data \
  --test-dir CatalogTests --view-model Catalog/People/UsersViewModel.swift \
  --sdk-version 1.0.4
```

The plan distinguishes new, identical and conflicting files. With `--apply`, the local CLI creates missing files only after its preflight succeeds. It retains existing files and stops on conflicts. The local coding agent performs the app-specific edits described in the plan, including injecting the domain provider, preserving the real HTTP contract and adding missing target memberships. After the original and new tests pass, run the same adoption command with `--record-adoption` before `adopt`. Add `--watch Catalog.xcodeproj/project.pbxproj` and any edited composition or test paths after `adopt`. A local receipt in `.cleannetwork/` records checksums of the reviewed files, including customized providers and the view model. A later preview reports these as retained and flags changes for review. An unchanged, reviewed integration creates zero files on a second application. The coverage is limited to the files listed in the receipt.

## Run the MCP service

The two read-only tools are `create_ios_project` and `plan_ios_migration`. They return the same deterministic plans as the local engine. A remote call takes selected identifiers, relative paths and SHA-256 digests. It does not require a GitHub token or read a consumer checkout. See the [Projects privacy policy](PROJECTS_PRIVACY.md) and [terms of service](PROJECTS_TERMS.md).

```sh
python3.14 -m venv /tmp/cleannetwork-projects-env
/tmp/cleannetwork-projects-env/bin/pip install -r project_tools/requirements.txt
/tmp/cleannetwork-projects-env/bin/python -m project_tools.server
```

The local Streamable HTTP endpoint is `http://127.0.0.1:8000/mcp`. To install a local test distribution, run the following in another terminal:

```sh
python3 -m project_tools.package_plugin --development --endpoint http://127.0.0.1:8000/mcp
unzip -q dist/projects-local/cleannetwork-projects-marketplace-0.2.0.zip -d /tmp/cleannetwork-project-tools
codex plugin marketplace add /tmp/cleannetwork-project-tools
codex plugin add cleannetwork-projects@cleannetwork-project-tools
```

Keep that directory available. In a new Codex session in the consumer workspace, ask: “Use CleanNetwork Projects to create a SwiftUI app named UserDemo with a tested Users feature.” To migrate an existing Users feature, ask to preserve its screen and live request contract. For work in a project that already uses the architecture, use the feature or bug prompts above.

## Host and package for OpenAI

Run the service behind HTTPS on a stable host you control. The container builds from the repository root:

```sh
docker build -f project_tools/Dockerfile -t cleannetwork-projects .
```

Set `HOST=0.0.0.0`, `PORT` to the listener port, and `PUBLIC_BASE_URL` to the external HTTPS origin. Route the public `/mcp` path to the service. When a proxy forwards a different Host header, set `MCP_ADDITIONAL_HOST_ORIGINS` to a comma-separated list of the exact HTTPS origins whose authorities the service should accept. For Firebase Hosting rewrites to Cloud Run, include the backend origin used by the rewrite and any additional site origins you serve. For example:

```sh
PUBLIC_BASE_URL=https://mcp.example.com
MCP_ADDITIONAL_HOST_ORIGINS=https://backend.example.com,https://site.example.com
```

Replace those fictional origins with the deployed origins. The additional list defaults to empty and accepts at most 16 origins of at most 2048 characters each. Credentials, paths other than `/`, query strings, fragments and wildcards are rejected. IPv6 literals and explicit ports are supported; HTTPS port 443 is accepted with or without the explicit port, while other ports must match exactly. These entries authorize Host headers only. `MCP_ALLOWED_ORIGINS` independently allows additional HTTPS browser Origin headers and does not authorize Host headers. `PUBLIC_BASE_URL` continues to authorize its own Host and Origin.

Check `/health` for `{"status":"ok"}`. The `/healthz` alias remains available for existing local checks, but use `/health` through Cloud Run: Google reserves some paths ending in `z`, which can return a frontend 404 before reaching the container. See [Cloud Run's reserved URL paths](https://docs.cloud.google.com/run/docs/known-issues#ah). Both health routes enforce the same Host and Origin validation as `/mcp`.

To serve a verification challenge, set `OPENAI_APPS_CHALLENGE` to the token shown for your domain in the portal. If the portal asks to verify the parent domain, serve the challenge on that exact host. Configure your provider to keep request bodies and tool arguments out of infrastructure logs.

Build the Projects ZIP with the production endpoint. The manifest includes the walkthrough above, release notes and eight review scenarios. Use `--demo-url` to supply a different public video URL.

```sh
python3 -m project_tools.package_plugin --endpoint "$PROJECTS_MCP_URL"
```

Use the plugin-root ZIP from `dist/projects/` for a new **With MCP** submission. The package includes the public MCP configuration and review cases. Uploading the original skills-only release or a loopback development build cannot connect that production service. Complete domain verification, tool scans and review in the [OpenAI portal](https://platform.openai.com/plugins).
