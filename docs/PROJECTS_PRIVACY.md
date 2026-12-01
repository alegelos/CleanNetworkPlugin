# CleanNetwork Projects privacy policy

CleanNetwork Projects is published by alegelos. It creates iOS project plans and source files using a template service. This policy covers the Projects plugin. The original CleanNetwork skills have their [own policy](PRIVACY.md).

## Data sent to the project service

When you request a project, the host sends the app name, bundle identifier and any file inventory it uses to check for conflicts. For migration it sends the Swift module, SDK version, selected relative paths and file digests. Paths, names and digests can identify parts of a project. Use neutral examples or aliases for confidential projects. The service has no need for file contents, API contracts, credentials or your repository URL.

The service uses these inputs in memory to produce a plan and return it to the host in the same request. Its application code does not save the arguments, generated files or a session history. The transport and hosting provider process connection information such as IP addresses and request times to deliver the service. Infrastructure retention depends on the operator's hosting configuration.

When adding a feature or fixing a bug in an existing CleanNetwork project, the coding agent reads the checkout through your AI host. These workflows and the optional ub-mode instructions do not send your source, logs or test data to the Projects MCP service.

## Your choices

You choose which project information to provide. A user with a local coding agent can inspect and apply the proposed changes on their own computer. After a reviewed migration, the local helper can store relative paths and checksums in a receipt under `.cleannetwork/` in your project. You can delete that receipt at any time. The public repository also supports running the generator locally. Your AI host handles conversations, tool calls and workspace permissions under its own policies. An Xcode build can download dependencies from GitHub, and an app you connect to a backend uses that backend's data practices.

## Support

[Project issues](https://github.com/alegelos/CleanNetworkPlugin/issues) are public. GitHub hosts issue content and account names under its own retention policy. You can edit your contributions or ask the maintainer about removal by referring to the issue number. Keep secrets and private source out of support requests.
