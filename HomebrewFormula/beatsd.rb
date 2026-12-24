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
  version "0.11.0"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-darwin-arm64.tar.gz"
      sha256 "cc10b0de9c1cdc016976c0f078099e8dc23a7561e4bb5526588c5ea0d2e72cce"
    end
    on_intel do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-darwin-amd64.tar.gz"
      sha256 "be60a764c5ef99a1a95860ce666d3bc045c318f6aa41286944766629bd0b9b05"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-linux-arm64.tar.gz"
      sha256 "14f6700295aa6fa338117a6e7deb25aee9f2a5e0f55b7575dd9855e6ff9ef63a"
    end
    on_intel do
      url "https://github.com/lanterno/beats/releases/download/v#{version}/beatsd-linux-amd64.tar.gz"
      sha256 "2111ed469e45f35c64334054df65a3691b106225bbe123aa85a43025b3f8af9d"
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
