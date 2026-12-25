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
  version "0.13.0"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-darwin-arm64.tar.gz"
      sha256 "a9701ded1a255fd30680a56157dd5c1a1912162cf033d1d43ff336206ec3c4b8"
    end
    on_intel do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-darwin-amd64.tar.gz"
      sha256 "984fd236ee01f9ff1aefdd61b261dda3824aa2c78cf9e54e063921af70556c0a"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-linux-arm64.tar.gz"
      sha256 "7a2735394eb9e95997e9448fe0f5559ffea36ec6af09d24cc0b1238736bd2ea4"
    end
    on_intel do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-linux-amd64.tar.gz"
      sha256 "0834dd5841a769601dfa76f37442872c68e6a7f60ee90c7058e2680bfcf9fd00"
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
