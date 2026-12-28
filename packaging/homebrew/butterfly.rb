# Homebrew cask template, filled at release: the Release workflow sets `version`
# and `sha256` (the SHA-256 of Butterfly-macOS.dmg as listed in SHA256SUMS) and
# attaches the filled butterfly.rb to the release. The zero placeholder below
# never matches a real download, so an unfilled cask fails closed.
cask "butterfly" do
  version "0.0.0"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"

  url "https://github.com/the6amboy-tech/butterfly/releases/download/v#{version}/Butterfly-macOS.dmg",
      verified: "github.com/the6amboy-tech/butterfly/"
  name "Butterfly"
  desc "Open-source voice and screen agent that clicks and types in your apps"
  homepage "https://github.com/the6amboy-tech/butterfly"

  livecheck do
    url :url
    strategy :github_latest
  end

  depends_on arch: :arm64
  depends_on macos: ">= :sonoma"

  app "Butterfly.app"

  zap trash: [
    "~/.config/butterfly",
    "~/.butterfly",
    "~/Library/Application Support/Butterfly",
    "~/Library/Logs/Butterfly",
    "~/Library/Preferences/ai.butterfly.app.plist",
  ]

  caveats <<~EOS
    Butterfly is not notarized yet. The first time you open it, macOS blocks it:
    open System Settings > Privacy & Security and click Open Anyway.
  EOS
end
