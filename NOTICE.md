# Provenance and license

Research-Trellis is a project-local configuration overlay for Trellis, not a fork or redistribution of its runtime. The upstream [`@mindfoldhq/trellis` 0.6.17 package](https://www.npmjs.com/package/@mindfoldhq/trellis/v/0.6.17) identifies its author as Mindfold LLC and its license as `AGPL-3.0-only`. See the [upstream source](https://github.com/mindfold-ai/trellis) and the verbatim upstream license in [LICENSE](LICENSE). Existing upstream notices in the included files are retained. This distribution, including the adapted overlay and the installation tools, uses the GNU Affero General Public License, version 3 only.

On 2026-11-11 the research customizations were extracted from the committed snapshot `981bf36522acf6614934f05c9dd1ddca0f8d6073`, which includes `399e79a` (research workflow and spec), `6e399b5` (skills and agents) and `709f626` (three platform context hooks). This version modifies those files for reuse with other research projects. These hashes identify the source of the customizations; the source repository's Git history, runtime state and research material are not included.

Install the upstream CLI separately. This repository provides the editable source of the files it distributes; it does not vendor Trellis scripts, Node dependencies, platform clients, or project data.
