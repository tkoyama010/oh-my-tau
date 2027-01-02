# Changelog

## [0.3.0](https://github.com/tkoyama010/oh-my-tau/compare/oh-my-tau-v0.2.1...oh-my-tau-v0.3.0) (2027-01-02)


### Features

* add MCP server support ([#112](https://github.com/tkoyama010/oh-my-tau/issues/112)) ([c445348](https://github.com/tkoyama010/oh-my-tau/commit/c44534823e05288a77617807f073b87311847fbc))


### Bug Fixes

* **deps:** require a docutils that has the two fixes ([#122](https://github.com/tkoyama010/oh-my-tau/issues/122)) ([9d8d146](https://github.com/tkoyama010/oh-my-tau/commit/9d8d14693f3d84807d6132fa7f5a0389294c2da6))
* make the Terraform workflow run against the state it manages ([#123](https://github.com/tkoyama010/oh-my-tau/issues/123)) ([743533b](https://github.com/tkoyama010/oh-my-tau/commit/743533bf7de6d64ab3ee3b87e42ed258a8c03bae))


### Documentation

* address the description to Pythonistas ([#120](https://github.com/tkoyama010/oh-my-tau/issues/120)) ([7dc9d88](https://github.com/tkoyama010/oh-my-tau/commit/7dc9d88f18a21f4e39b2959bba71bd57fb553355))
* do not file reports or proposals upstream in Tau ([#116](https://github.com/tkoyama010/oh-my-tau/issues/116)) ([19fba37](https://github.com/tkoyama010/oh-my-tau/commit/19fba377fa7b52b94e3b9861b6a26659fb3f4e0b))
* explain how to run oh-my-tau from a checkout ([#113](https://github.com/tkoyama010/oh-my-tau/issues/113)) ([a51015f](https://github.com/tkoyama010/oh-my-tau/commit/a51015fa5bdf87415a086e6f7c89c5e7459acf4a))


### Continuous Integration

* let the Transifex agent take extra instructions ([#119](https://github.com/tkoyama010/oh-my-tau/issues/119)) ([891fbdc](https://github.com/tkoyama010/oh-my-tau/commit/891fbdc2de8f5f4a71539f7f57f4ee1fcfacfe7d))

## [0.2.1](https://github.com/tkoyama010/oh-my-tau/compare/oh-my-tau-v0.2.0...oh-my-tau-v0.2.1) (2026-12-30)

### Bug Fixes

- close the language server and debug adapter pipes on shutdown ([#91](https://github.com/tkoyama010/oh-my-tau/issues/91)) ([28c9f7f](https://github.com/tkoyama010/oh-my-tau/commit/28c9f7ff79b15bd05136625bbbf5d45c45cc186a))

## [0.2.0](https://github.com/tkoyama010/oh-my-tau/compare/oh-my-tau-v0.1.1...oh-my-tau-v0.2.0) (2026-12-29)

### Features

- add a hash-anchored edit tool ([#66](https://github.com/tkoyama010/oh-my-tau/issues/66)) ([53363aa](https://github.com/tkoyama010/oh-my-tau/commit/53363aadd79fe4751b7f1bfabeb94bdc004d911f))
- add a plan mode extension ([#63](https://github.com/tkoyama010/oh-my-tau/issues/63)) ([de6479c](https://github.com/tkoyama010/oh-my-tau/commit/de6479ce569554fff2f52968e119887363264d81))
- add an approval gate for destructive tools ([#65](https://github.com/tkoyama010/oh-my-tau/issues/65)) ([067b67f](https://github.com/tkoyama010/oh-my-tau/commit/067b67fe2599693ac2073a50ca290877b0741055))
- add browser tools ([#70](https://github.com/tkoyama010/oh-my-tau/issues/70)) ([f295d60](https://github.com/tkoyama010/oh-my-tau/commit/f295d6064211ba083ed1cea39d79d11c59a18165))
- add cross-session memory ([#67](https://github.com/tkoyama010/oh-my-tau/issues/67)) ([4285be9](https://github.com/tkoyama010/oh-my-tau/commit/4285be926463c13004f47115f23c8382925b7f22))
- add debugger tools over DAP ([#69](https://github.com/tkoyama010/oh-my-tau/issues/69)) ([70faf85](https://github.com/tkoyama010/oh-my-tau/commit/70faf85a57f2dba07a7568110981362e6387eb73))
- add LSP-backed tools ([#68](https://github.com/tkoyama010/oh-my-tau/issues/68)) ([9a95d86](https://github.com/tkoyama010/oh-my-tau/commit/9a95d86f8b3b65079d58f3e4aef636b9373d6ca9))
- bundle the rtk extension ([#42](https://github.com/tkoyama010/oh-my-tau/issues/42)) ([6dfa0b3](https://github.com/tkoyama010/oh-my-tau/commit/6dfa0b36dd0bc9c1844aa3002d29b5fa031ba309))
- bundle the web access extension ([#43](https://github.com/tkoyama010/oh-my-tau/issues/43)) ([e98a311](https://github.com/tkoyama010/oh-my-tau/commit/e98a3116a6a0751f842a1af68f5b873666b05d17))
- **ci:** add the tau coding agent action and use it for nightly failures ([#60](https://github.com/tkoyama010/oh-my-tau/issues/60)) ([17d082c](https://github.com/tkoyama010/oh-my-tau/commit/17d082c1fd9f8e315ecd93a0a1555788508abbd4))
- scaffold the oh-my-tau distribution ([#1](https://github.com/tkoyama010/oh-my-tau/issues/1)) ([1b6ad75](https://github.com/tkoyama010/oh-my-tau/commit/1b6ad758c95320450c0840d40a80ef3676dd2326))
- ship a curated provider, theme and prompt pack ([#64](https://github.com/tkoyama010/oh-my-tau/issues/64)) ([ec5c487](https://github.com/tkoyama010/oh-my-tau/commit/ec5c4873ff0615879ab5bf95593bbe481738e6a0))

### Bug Fixes

- **ci:** keep prerelease upgrades to Tau in the nightly job ([#59](https://github.com/tkoyama010/oh-my-tau/issues/59)) ([0982566](https://github.com/tkoyama010/oh-my-tau/commit/098256661116150f6b32ef3c69c0b9a294fffd37))
- **ci:** open the release pull request with a token that starts CI ([#72](https://github.com/tkoyama010/oh-my-tau/issues/72)) ([bfacc42](https://github.com/tkoyama010/oh-my-tau/commit/bfacc424d61bda2be934b9bbfbb06a130a94c301))
- **ci:** start the checks on the pull requests automation opens ([#74](https://github.com/tkoyama010/oh-my-tau/issues/74)) ([6f78f98](https://github.com/tkoyama010/oh-my-tau/commit/6f78f98112b414586fd5163c40ceaa0277f341b6))
- drop the release pull request check dispatch ([#22](https://github.com/tkoyama010/oh-my-tau/issues/22)) ([e280422](https://github.com/tkoyama010/oh-my-tau/commit/e2804221b9bca48ca623c9cce0ced0be844d3f12))
- give the release pull request its checks without a token ([#20](https://github.com/tkoyama010/oh-my-tau/issues/20)) ([91300a7](https://github.com/tkoyama010/oh-my-tau/commit/91300a7ecc489079f4d875faaa17c2be4abee5b9))
- run the Tau installed with this package ([#3](https://github.com/tkoyama010/oh-my-tau/issues/3)) ([ed686dc](https://github.com/tkoyama010/oh-my-tau/commit/ed686dc66ffb6eade4fe9402f4bb1823db8bbd8e))

### Documentation

- add citation metadata ([#28](https://github.com/tkoyama010/oh-my-tau/issues/28)) ([fc3edbf](https://github.com/tkoyama010/oh-my-tau/commit/fc3edbf414c4ab65b91efd14b8d09d8645dda5a2))
- add the community health files and issue templates ([#10](https://github.com/tkoyama010/oh-my-tau/issues/10)) ([25f43e1](https://github.com/tkoyama010/oh-my-tau/commit/25f43e1fc5d0d5ba7452fd81c0bc71796ba77539))
- draw the context and container views as Mermaid fences ([#30](https://github.com/tkoyama010/oh-my-tau/issues/30)) ([12f27ff](https://github.com/tkoyama010/oh-my-tau/commit/12f27ffbd3735444c783dbac423763bbc7e2c45b))
- publish documentation on Read the Docs with Japanese translation ([#23](https://github.com/tkoyama010/oh-my-tau/issues/23)) ([60c9f88](https://github.com/tkoyama010/oh-my-tau/commit/60c9f886382ff853bf86b54cef973ade4686ce9b))
- record architecture decisions with MADR ([#15](https://github.com/tkoyama010/oh-my-tau/issues/15)) ([c4b1a14](https://github.com/tkoyama010/oh-my-tau/commit/c4b1a14f66088b1fd7b7ec9d8114be2c4244f149))
- record the architecture diagram decision as ADR-0004 ([#26](https://github.com/tkoyama010/oh-my-tau/issues/26)) ([7db0504](https://github.com/tkoyama010/oh-my-tau/commit/7db050449ecb4a4a378947665eaf602e979907c8))

### Continuous Integration

- add a manually dispatched Pi agent workflow ([#17](https://github.com/tkoyama010/oh-my-tau/issues/17)) ([4e27db8](https://github.com/tkoyama010/oh-my-tau/commit/4e27db880086ef0465fb5e618cfcf0ca47ce338a))
- allow the test workflow to be dispatched on a branch ([#18](https://github.com/tkoyama010/oh-my-tau/issues/18)) ([0cd0b3b](https://github.com/tkoyama010/oh-my-tau/commit/0cd0b3befa9f13d596813017d86dba9294e2fb55))
- automate releases with release-please ([#8](https://github.com/tkoyama010/oh-my-tau/issues/8)) ([20eaa5d](https://github.com/tkoyama010/oh-my-tau/commit/20eaa5df63e2ebd4dbb8bcaa81d169c8a32d74ee))
- lint and test every pull request ([#6](https://github.com/tkoyama010/oh-my-tau/issues/6)) ([8c8d881](https://github.com/tkoyama010/oh-my-tau/commit/8c8d8815d88f2e6ab8c5bc4fac14f17d261149a2))
- make the generated message catalogs reproducible ([#27](https://github.com/tkoyama010/oh-my-tau/issues/27)) ([336b539](https://github.com/tkoyama010/oh-my-tau/commit/336b539f7eae41e6286aa6954d3b274495518301))
- publish to PyPI on release ([#2](https://github.com/tkoyama010/oh-my-tau/issues/2)) ([a137aff](https://github.com/tkoyama010/oh-my-tau/commit/a137affbdcf1dc3ab7a225807ab651c69d974684))
- require Conventional Commits pull request titles ([#7](https://github.com/tkoyama010/oh-my-tau/issues/7)) ([8ef11ac](https://github.com/tkoyama010/oh-my-tau/commit/8ef11ac2d12465be4a0ef02a5278149d9b9dafe3))
- skip the pull request title check for translation branches ([#46](https://github.com/tkoyama010/oh-my-tau/issues/46)) ([ca09cb6](https://github.com/tkoyama010/oh-my-tau/commit/ca09cb69d05abdfbdada6d7edb42bee637eee795))
- test against prerelease Tau every week ([#14](https://github.com/tkoyama010/oh-my-tau/issues/14)) ([7dbc3a3](https://github.com/tkoyama010/oh-my-tau/commit/7dbc3a3ef5987436c77f94962f0ae857fe0ed48a))
- test one Python version on macOS ([#33](https://github.com/tkoyama010/oh-my-tau/issues/33)) ([eb119a5](https://github.com/tkoyama010/oh-my-tau/commit/eb119a5feea677e962c43b62ff6a4ea428a34f79))
- use the openrouter provider in the pi workflows ([#71](https://github.com/tkoyama010/oh-my-tau/issues/71)) ([77f645b](https://github.com/tkoyama010/oh-my-tau/commit/77f645be3981ae044b7af8495bed3169299a78df))
