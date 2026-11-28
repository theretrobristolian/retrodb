"""Curated, reviewable console profiles. No third-party API credentials required."""
PROFILES = {
    "wii": {
        "uk": "8 December 2006", "jp": "2 December 2006", "us": "19 November 2006",
        "predecessor": None, "successor": None,
        "media": "Wii optical discs; optional digital WiiWare distribution",
        "cpu": "IBM Broadway PowerPC processor",
        "memory": "24 MB main 1T-SRAM plus 64 MB external GDDR3",
        "video": "Composite, component YPbPr and RGB SCART (regional hardware differences)",
        "audio": "Stereo analogue; Dolby Pro Logic II support",
        "ports": "USB 2.0, GameCube ports on early revisions, Bluetooth controllers, SD card",
        "storage": "Internal flash, SD cards and external USB storage with homebrew software",
        "generation": "Seventh",
        "overview": "Nintendo's motion-controlled Wii launched in 2006. RetroDB indexes its WBFS disc images read-only using six-character disc IDs. RetroAchievements has supported Wii since March 2026; filename/ID matches are not verified hashes.",
        "revisions": "Original RVL-001, Family Edition RVL-101 and Wii mini RVL-201.",
        "accessories": "Wii Remote, Nunchuk, Sensor Bar, Classic Controller, Wii Balance Board.",
        "guides": ["WBFS game folder and disc ID conventions", "Disc ID versus RetroAchievements hash verification", "Wii and Dolphin compatibility"],
    },
    "sega-32x": {
        "uk": "January 1995", "jp": "3 December 1994", "us": "21 November 1994",
        "predecessor": None, "successor": None,
        "media": "Sega 32X cartridges; expansion for Sega Mega Drive / Genesis",
        "cpu": "Two Hitachi SH-2 32-bit RISC processors",
        "memory": "256 KB work RAM; video and frame buffers",
        "video": "Video passthrough and overlay using Mega Drive / Genesis output",
        "audio": "PWM sound plus Mega Drive / Genesis audio",
        "ports": "Uses host Mega Drive / Genesis controller ports",
        "storage": "Cartridge ROM; some titles offer battery-backed saves",
        "generation": "Fourth",
        "overview": "Sega 32X adds 32-bit processing to the Mega Drive / Genesis. RetroDB audits each ZIP ROM against the official RetroAchievements MD5 catalogue.",
        "revisions": "Regional hardware variants for Mega Drive and Genesis hosts; compatibility depends on the host system and required cables.",
        "accessories": "Required video mixing cable and power supply; compatible host console.",
        "guides": ["32X cartridge compatibility", "ROM content hash versus ZIP hash", "RetroAchievements supported versions and region differences"]
    },
    "playstation": {
        "uk":"29 September 1995","jp":"3 December 1994","us":"9 September 1995",
        "predecessor":None,"successor":"playstation-2","media":"CD-ROM","cpu":"MIPS R3000A-compatible, 32-bit, ~33.9 MHz",
        "memory":"2 MB main RAM, 1 MB frame buffer, 512 KB sound RAM",
        "video":"RF (via adapter), composite, RGB SCART, S-Video (region/model dependent)",
        "audio":"Stereo analogue RCA / AV Multi Out; digital audio on selected revisions",
        "ports":"2 controller ports; 2 memory-card slots",
        "storage":"External memory cards: 15 game blocks per standard card",
        "generation":"Fifth","overview":"Sony's first PlayStation established CD-based 3D gaming as a mass-market format.",
        "revisions":"Early SCPH-100x units through later cost-reduced revisions; the compact PS one arrived in 2000.",
        "accessories":"Dual Analog and DualShock controllers, multitap, memory cards, link cable, light guns, steering wheels.",
        "guides":["Composite versus RGB SCART video setup","Memory card care and backup","Disc compatibility and region basics"]
    },
    "playstation-2": {
        "uk":"24 November 2000","jp":"4 March 2000","us":"26 October 2000",
        "predecessor":"playstation","successor":"playstation-3","media":"DVD-ROM, CD-ROM, DVD-Video",
        "cpu":"Emotion Engine (~294 MHz initial models)","memory":"32 MB RDRAM",
        "video":"Composite, RGB SCART, S-Video, component YPbPr; RF via adapter",
        "audio":"Analogue stereo, optical S/PDIF digital output",
        "ports":"2 controller ports; 2 memory-card slots; USB; expansion options vary by revision",
        "storage":"8 MB standard memory cards; expansion-bay HDD on compatible fat models",
        "generation":"Sixth","overview":"Sony's DVD-capable successor combined a large software library with backwards compatibility for many original PlayStation games.",
        "revisions":"Original fat models, expansion-bay variants, and compact slim redesigns with different network and storage capabilities.",
        "accessories":"DualShock 2, multitap, EyeToy, network adapter, HDD, steering wheels, light guns.",
        "guides":["RGB SCART and component output","Network adapter and online play","Memory card and Free McBoot basics"]
    },
    "playstation-3": {
        "uk":"23 March 2007","jp":"11 November 2006","us":"17 November 2006",
        "predecessor":"playstation-2","successor":None,"media":"Blu-ray Disc, DVD, CD",
        "cpu":"Cell Broadband Engine","memory":"256 MB XDR system + 256 MB GDDR3 graphics",
        "video":"HDMI, analogue AV Multi Out (including component on supported cables)",
        "audio":"HDMI multichannel, optical digital, analogue stereo",
        "ports":"USB ports vary by revision; wireless Bluetooth controllers",
        "storage":"Replaceable internal 2.5-inch SATA HDD on retail models",
        "generation":"Seventh","overview":"The PlayStation 3 brought Blu-ray playback, high-definition gaming and PlayStation Network to Sony's console family.",
        "revisions":"Original fat hardware, slimmer revisions, and super-slim top-loading models; PS2 backwards compatibility differs significantly.",
        "accessories":"Sixaxis, DualShock 3, PlayStation Eye, Move, Bluetooth headset, steering wheels.",
        "guides":["HDMI and audio setup","Internal drive replacement","Model-specific backward compatibility"]
    },
    "playstation-portable": {
        "uk":"1 September 2005","jp":"12 December 2004","us":"24 March 2005",
        "predecessor":None,"successor":None,"media":"UMD optical discs; Memory Stick PRO Duo",
        "cpu":"MIPS-based Allegrex, up to 333 MHz","memory":"32 MB RAM on PSP-1000; 64 MB on PSP-2000 and later",
        "video":"Built-in LCD; composite/component TV output on supported later models",
        "audio":"Stereo speakers, 3.5 mm headphone output",
        "ports":"Integrated controls; USB; Wi-Fi (802.11b on supported retail models)",
        "storage":"Memory Stick Duo / PRO Duo; internal storage varies on PSP Go",
        "generation":"Seventh","overview":"Sony's first PlayStation handheld combined portable 3D gaming, UMD media and wireless multiplayer.",
        "revisions":"PSP-1000, PSP-2000, PSP-3000, digital-only PSP Go, and PSP Street/E1000 with notable hardware and connectivity differences.",
        "accessories":"Memory Stick PRO Duo, protective cases, TV-output cables, camera, GPS accessory, headphones.",
        "guides":["Memory Stick preparation","UMD and digital games","Wireless network compatibility"]
    }
}

# Original Xbox reference and modification catalogue.
PROFILES["xbox"] = {
    "uk": "14 March 2002",
    "jp": "22 February 2002",
    "us": "15 November 2001",
    "predecessor": None,
    "successor": "xbox-360",
    "generation": "Sixth",
    "overview": "Microsoft's first Xbox combined PC-derived hardware, an internal hard disk and Ethernet. RetroDB catalogues original Xbox XISOs by embedded XBE title ID and executable checksum.",
    "cpu": "Custom Intel Pentium III (Coppermine), 733 MHz, 128 KiB L2 cache",
    "gpu": "NVIDIA NV2A, 233 MHz; integrated northbridge and programmable graphics",
    "memory": "64 MiB unified DDR SDRAM, 128-bit bus, theoretical 6.4 GB/s",
    "media": "DVD-ROM; CD media support varies by drive",
    "video": "Composite, RGB SCART, S-Video and YPbPr component; PAL/NTSC and HD modes depend on region, software and cable",
    "audio": "Analogue stereo; Dolby Digital 5.1 via compatible optical audio adapter",
    "ports": "4 proprietary USB-derived controller ports, 10/100 Ethernet, AV port",
    "storage": "8 or 10 GB internal PATA HDD, FATX filesystem, ATA security locking on stock firmware",
    "revisions": "Retail revisions 1.0–1.6b. Early 1.0 boards have a GPU fan; later boards use passive GPU cooling. Video encoder families include Conexant, Focus and Xcalibur. Revision 1.6 changes the LPC and RAM layout; identify the motherboard before choosing parts.",
    "accessories": "Duke and Controller S, memory units, DVD Playback Kit, Xbox Live Communicator, component HD AV pack, system-link networking.",
    "sources": [
        [
            "Xbox hardware overview",
            "https://xboxdevwiki.net/Xbox_Hardware_Overview"
        ],
        [
            "Motherboard revisions",
            "https://xboxdevwiki.net/Hardware_Revisions"
        ],
        [
            "Architecture analysis",
            "https://www.copetti.org/writings/consoles/xbox/"
        ]
    ],
    "modifications": [
        {
            "category": "Preservation",
            "title": "Clock capacitor and recapping",
            "difficulty": "Inspection / soldering",
            "description": "Inspect for leakage and trace corrosion, especially early revisions. On 1.6/1.6b a working clock capacitor is required; replace rather than simply remove it. Inspect CPU capacitors, cooling and power supply condition.",
            "url": "https://consolemods.org/wiki/Xbox:Clock_Capacitor"
        },
        {
            "category": "Hardware",
            "title": "128 MiB RAM upgrade",
            "difficulty": "Advanced microsoldering",
            "description": "Earlier boards have spare RAM footprints. 1.6/1.6b require a specialist stacked-chip method. A compatible BIOS is required; benefits mainly homebrew and selected patched games, not automatic improvements to every retail title.",
            "url": "https://consolemods.org/wiki/Xbox:RAM_Upgrade"
        },
        {
            "category": "Hardware",
            "title": "CPU upgrade (1.0–1.4 GHz)",
            "difficulty": "Specialist rework",
            "description": "Replacement CPU and interposer projects can increase clock speed. Requires specialist BGA rework, compatible cooling and firmware/game patches; some games have timing issues.",
            "url": "https://consolemods.org/wiki/Xbox:Modding_Hardware_List"
        },
        {
            "category": "Hardware",
            "title": "SATA HDD / SSD upgrade",
            "difficulty": "Intermediate",
            "description": "Use a compatible IDE-to-SATA adapter, suitable 80-conductor cable and FATX-aware formatting tools. Capacity and locking requirements depend on firmware. Back up EEPROM and saves first.",
            "url": "https://fatxplorer.eaton-works.com/"
        },
        {
            "category": "Video",
            "title": "XboxHD+ / internal HDMI",
            "difficulty": "Advanced soldering",
            "description": "Digital video conversion with support for original Xbox video modes. Choose the correct kit for motherboard revision and modchip generation; HDMI does not automatically upscale all games.",
            "url": "https://github.com/MakeMHz/xbox-hd-plus"
        },
        {
            "category": "Video",
            "title": "External HDMI / component adapter",
            "difficulty": "Plug-in",
            "description": "A reversible option using the original AV output; quality and supported modes vary. Useful when retaining original hardware.",
            "url": "https://consolemods.org/wiki/Xbox:Frequently_Asked_Questions_(FAQ)"
        },
        {
            "category": "Firmware and modchips",
            "title": "Project Stellar / Stellar Plus",
            "difficulty": "Soldering",
            "description": "MakeMHz LPC-based enhancement platform with StellarOS. The original Stellar has been superseded by Stellar Plus; check compatible HDMI kits and revision-specific installation requirements.",
            "url": "https://makemhz.com/products/project-stellar-plus"
        },
        {
            "category": "Firmware and modchips",
            "title": "Xenium / OpenXenium",
            "difficulty": "Soldering",
            "description": "LPC modchip family with BIOS banks and recovery options. OpenXenium is an open hardware implementation; 1.6 boards require revision-specific LPC work.",
            "url": "https://consolemods.org/wiki/Xbox:OpenXenium"
        },
        {
            "category": "Firmware and modchips",
            "title": "Cerbios",
            "difficulty": "Firmware configuration",
            "description": "Community BIOS with large-drive support, disc-image attachment and hardware upgrade support. Check release notes for BIOS version, storage settings and board compatibility.",
            "url": "https://github.com/Cerbios/Cerbios-Xbox"
        },
        {
            "category": "Firmware and modchips",
            "title": "TSOP flash",
            "difficulty": "Intermediate soldering / firmware",
            "description": "Reflash onboard BIOS on compatible early boards after enabling write access; not available on 1.6/1.6b. Keep a recovery strategy and verify BIOS size.",
            "url": "https://consolemods.org/wiki/Xbox:Getting_Started"
        },
        {
            "category": "Firmware and modchips",
            "title": "Rocky5 softmod / ENDGAME",
            "difficulty": "Software",
            "description": "Run homebrew and alternative dashboards without installing a modchip. ENDGAME offers a disc-free exploit route on compatible stock dashboards. Hardware upgrade support is not equivalent to a hardmod.",
            "url": "https://github.com/Rocky5/Xbox-Softmodding-Tool"
        },
        {
            "category": "Dashboards and tools",
            "title": "XBMC4Gamers",
            "difficulty": "Software",
            "description": "Game-oriented dashboard with artwork, library browsing and customisation. Can launch supported installed games and homebrew on a modified console.",
            "url": "https://github.com/Rocky5/XBMC4Gamers"
        },
        {
            "category": "Dashboards and tools",
            "title": "FATXplorer",
            "difficulty": "PC utility",
            "description": "Manage Xbox FATX disks and prepare compatible replacement storage. Preserve EEPROM backups and original drive data.",
            "url": "https://fatxplorer.eaton-works.com/"
        },
        {
            "category": "Online and networking",
            "title": "Insignia",
            "difficulty": "Network setup",
            "description": "Community replacement for original Xbox Live. Register the console and follow service-specific DNS and compatibility guidance; supported titles and features vary.",
            "url": "https://insignia.live/"
        },
        {
            "category": "Online and networking",
            "title": "XLink Kai",
            "difficulty": "Network setup",
            "description": "Tunnels system-link multiplayer over the internet; distinct from Insignia and useful for compatible LAN games.",
            "url": "https://www.teamxlink.co.uk/"
        },
        {
            "category": "Emulation and library",
            "title": "xemu / Recalbox",
            "difficulty": "Software",
            "description": "Emulate original Xbox games using XISOs and required firmware plus a virtual hard disk. For network-hosted Recalbox SHARE, SMB 3.1.1 resolved HDD locking on the RetroDB test setup; results may vary.",
            "url": "https://xemu.app/docs/"
        }
    ]
}
