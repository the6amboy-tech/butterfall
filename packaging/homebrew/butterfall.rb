# Homebrew cask template, filled at release: the Release workflow sets `version`
# and `sha256` (the SHA-256 of Butterfall-macOS.dmg as listed in SHA256SUMS) and
# attaches the filled butterfall.rb to the release. The zero placeholder below
# never matches a real download, so an unfilled cask fails closed.
cask "butterfall" do
  version "0.0.0"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"

  url "https://github.com/the6amboy-tech/butterfall/releases/download/v#{version}/Butterfall-macOS.dmg",
      verified: "github.com/the6amboy-tech/butterfall/"
  name "Butterfall"
  desc "Open-source voice and screen agent that clicks and types in your apps"
  homepage "https://butterfall.run/"

  livecheck do
    url :url
    strategy :github_latest
  end

  depends_on arch: :arm64
  depends_on macos: ">= :sonoma"

  app "Butterfall.app"

  zap trash: [
    "~/.config/butterfall",
    "~/.butterfall",
    "~/Library/Application Support/Butterfall",
    "~/Library/Logs/Butterfall",
    "~/Library/Preferences/ai.butterfall.app.plist",
  ]

  caveats <<~EOS
    Butterfall is not notarized yet. The first time you open it, macOS blocks it:
    open System Settings > Privacy & Security and click Open Anyway.
  EOS
end
