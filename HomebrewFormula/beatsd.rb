# frozen_string_literal: true

# Homebrew formula for beatsd, the Beats ambient flow tracking daemon.
#
# This directory is the tap. Homebrew reads a tapped repo's
# HomebrewFormula/, so this repo is itself the tap lanterno/beats; as it is
# not named homebrew-<x>, users tap it by URL:
#
#   brew tap lanterno/beats https://github.com/lanterno/beats
#   brew trust --formula lanterno/beats/beatsd
#   brew install beatsd
#
# On every release tag, .github/workflows/release-daemon.yml runs bump.sh
# beside this file, which rewrites the version line and the four sha256
# lines, and commits the result to main. Edit anything else freely in a
# pull request; bump.sh finds each sha256 on the line after the url that
# names its archive, so keep them paired.
class Beatsd < Formula
  desc "Ambient flow tracking daemon for Beats"
  homepage "https://github.com/lanterno/beats"
  version "0.17.0"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-darwin-arm64.tar.gz"
      sha256 "f59f6b5e086bf260bedc4cb71aade430f5353ebadd6e380d419ecebcf0642bf6"
    end
    on_intel do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-darwin-amd64.tar.gz"
      sha256 "dda855f8fa15ec72d0a69b5cdcb3757a9f5c901c0b080edc8a65078856fa2217"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-linux-arm64.tar.gz"
      sha256 "e565972dfbfa551ec323fcb64f12f9faa25ad14ac51ef9d758e50f2a9c8d9c08"
    end
    on_intel do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-linux-amd64.tar.gz"
      sha256 "ecd24ba858429b52adb84d666280a2fd7eadc6d621c28e6724e534cfbb12bac3"
    end
  end

  def install
    bin.install "beatsd"
  end

  service do
    run [opt_bin/"beatsd", "run"]
    keep_alive true
    log_path var/"log/beatsd.log"
    error_log_path var/"log/beatsd.log"
  end

  test do
    # The release build stamps the tag into the binary (-X main.version),
    # so this fails if the tarball is not the release the formula names.
    assert_match "beatsd v#{version}", shell_output("#{bin}/beatsd version")
  end
end
