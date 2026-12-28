# CleanNetwork Projects for Claude

In **Plugins → Add → Add marketplace → Add from a repository**, enter
`https://github.com/alegelos/CleanNetworkPlugin`. Select **CleanNetwork Projects**
in the `cleannetwork-tools` marketplace and click **Add**. It includes the three
CleanNetwork integration skills, plus `ios-projects` and the optional `ub-mode`.

To install directly in Claude Code, run these commands once. If you already
added the marketplace, run `claude plugin marketplace update cleannetwork-tools`
in place of the first command.

```sh
claude plugin marketplace add alegelos/CleanNetworkPlugin
claude plugin install cleannetwork-projects@cleannetwork-tools --scope user
```

Open a new Claude Code session in your app or library. Try
`/cleannetwork-projects:ios-projects Add a name filter to Users and test it.`
The agent follows the existing architecture and runs the project's tests.
For test-driven work, invoke `/cleannetwork-projects:ub-mode` explicitly.

To create a SwiftUI app or migrate an existing Users feature in Claude chat
or Cowork, connect the Projects server under **Connectors** on the plugin
page. Your organization may require an owner to enable the connector.
Claude Code loads the bundled server configuration. The tools send selected
project identifiers, relative paths and file hashes to `cleannetwork.vapai.me`.
Adding features and fixing bugs works locally with access to the project files.

[Project workflows](https://github.com/alegelos/CleanNetworkPlugin/blob/main/docs/PROJECTS.md)
· [Privacy](https://github.com/alegelos/CleanNetworkPlugin/blob/main/docs/PROJECTS_PRIVACY.md)
· [Terms](https://github.com/alegelos/CleanNetworkPlugin/blob/main/docs/PROJECTS_TERMS.md)
