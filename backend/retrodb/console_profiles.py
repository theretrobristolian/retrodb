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


# Sega Saturn hardware and preservation reference.
PROFILES["saturn"] = {
    "uk": "8 July 1995",
    "jp": "22 November 1994",
    "us": "11 May 1995",
    "predecessor": None,
    "successor": "dreamcast",
    "generation": "Fifth",
    "overview": "Sega's 32-bit CD-ROM console uses two SH-2 CPUs and separate sprite/polygon and background graphics processors. RetroDB preserves Saturn discs as single BIN/CUE images (with an ISO/CUE exception for the 240p Test Suite), checking ordered track SHA-1 against Redump independently of RetroAchievements hashes.",
    "cpu": "Dual Hitachi SH-2 32-bit RISC CPUs, approximately 28.6 MHz NTSC / 26.8 MHz PAL; SCU DSP; dedicated SH-1 CD controller",
    "gpu": "VDP1: sprites, textured quadrilaterals and polygons; VDP2: scrolling backgrounds, rotation planes and display compositing",
    "memory": "2 MiB work RAM; 1.5 MiB video RAM including framebuffers; 512 KiB sound RAM; 512 KiB CD buffer; 32 KiB battery-backed save RAM",
    "media": "2× CD-ROM, audio CD, CD+G; Video CD with optional MPEG decoder",
    "video": "RGB SCART, composite, S-Video, optional RF adapter; 240p/288p and interlaced/high-resolution modes depending on software and region",
    "audio": "Yamaha SCSP with Motorola 68EC000 sound CPU; 32 slots, PCM/FM synthesis, stereo analogue output",
    "ports": "Two controller ports, cartridge expansion slot, rear MPEG expansion connector, serial communications connector, AV output",
    "storage": "32 KiB internal battery-backed SRAM; CR2032; optional 512 KiB backup RAM cartridge; 1 MiB/4 MiB expansion RAM cartridges are not save storage",
    "revisions": "Model 1 (oval buttons) and Model 2 (round buttons), with multiple VA motherboard revisions. Japanese grey/white and regional black variants, Victor V-Saturn, Hitachi Hi-Saturn and Samsung Saturn. Shell style alone does not establish motherboard or 20/21-pin CD connector compatibility.",
    "accessories": "Standard digital pads (early Western and Japanese-style six-button designs); 3D Control Pad (analogue stick and triggers, NiGHTS); Arcade Racer steering wheel; Virtua Gun / Stunner CRT light gun; Twin Stick (Virtual On); arcade stick; six-player multitap; mouse; keyboard and NetLink keyboard adapter; 512 KiB Backup RAM Cartridge; 1 MiB and 4 MiB RAM expansion cartridges; game-specific ROM cartridges; Video CD/Movie Card MPEG decoder (selected games and VCD playback); 28.8 kbps US NetLink modem (cartridge slot; compatible direct-dial games), Japanese modem variants; serial link cable for compatible titles.",
    "guides": [
        "Identify the VA motherboard revision and CD connector before buying an ODE",
        "Back up internal saves before replacing CR2032 or installing FRAM",
        "Check ODE-specific image format and firmware requirements; retain verified original track data",
        "Original light guns require compatible CRT display timing"
    ],
    "sources": [
        [
            "Sega hardware overview manual",
            "https://www.infochunk.com/saturn/segahtml_en/hard/intr/hon/p02_10.htm"
        ],
        [
            "Saturn hardware architecture",
            "https://www.retroreversing.com/saturn-architecture"
        ],
        [
            "Saturn ODE comparison",
            "https://www.segasaturnshiro.com/saturn-community-projects/saturn-ode-comparison-chart/"
        ],
        [
            "ConsoleMods Saturn reference",
            "https://consolemods.org/wiki/Saturn:Saturn_Mods_Wiki"
        ]
    ],
    "modifications": [
        {
            "category": "Optical drive alternatives",
            "title": "Fenrir",
            "difficulty": "Internal plug-in",
            "description": "SD-based drive replacement. Check motherboard and 20/21-pin support, firmware and image format. Single BIN/CUE compatibility may depend on layout; retain original track data.",
            "url": "https://consolemods.org/wiki/Saturn:Fenrir"
        },
        {
            "category": "Optical drive alternatives",
            "title": "Rhea / Phoebe",
            "difficulty": "Internal plug-in",
            "description": "SD-based drive replacements for 20-pin and 21-pin mechanisms respectively; use supported disc formats and revision-specific instructions.",
            "url": "https://consolemods.org/wiki/Saturn:Phoebe/Rhea"
        },
        {
            "category": "Optical drive alternatives",
            "title": "Terraonion MODE",
            "difficulty": "Internal plug-in",
            "description": "Drive replacement with SATA, USB and microSD storage options. Check current firmware and installation requirements.",
            "url": "https://www.segasaturnshiro.com/saturn-community-projects/saturn-ode-comparison-chart/"
        },
        {
            "category": "Optical drive alternatives",
            "title": "Satiator",
            "difficulty": "Plug-in",
            "description": "Uses rear MPEG expansion connector, retaining the original optical drive and cartridge slot. Cannot coexist with a Movie Card in that connector.",
            "url": "https://consolemods.org/wiki/Saturn:Satiator"
        },
        {
            "category": "Optical drive alternatives",
            "title": "SAROO",
            "difficulty": "Plug-in",
            "description": "Cartridge-slot SD loader, retaining original optical drive and MPEG slot. Game compatibility and save/RAM behaviour depend on firmware and hardware; occupies cartridge slot.",
            "url": "https://github.com/tpunix/SAROO"
        },
        {
            "category": "Preservation",
            "title": "FRAM save memory upgrade",
            "difficulty": "Advanced soldering",
            "description": "Replace battery-backed save SRAM with compatible nonvolatile FRAM. Back up saves first; CR2032 is still needed for clock and other battery-backed functions. Verify motherboard-specific pinout and circuit requirements.",
            "url": "https://consolemods.org/wiki/Saturn:FRAM_Mod"
        },
        {
            "category": "Preservation",
            "title": "Battery, capacitors and optical drive maintenance",
            "difficulty": "Inspection / soldering",
            "description": "Inspect CR2032, capacitors, power supply and disc mechanism. Back up saves before battery removal; avoid adjusting laser potentiometers without diagnosis.",
            "url": "https://consolemods.org/wiki/Saturn:Saturn_Mods_Wiki"
        },
        {
            "category": "Region and firmware",
            "title": "Region-free BIOS",
            "difficulty": "Advanced soldering",
            "description": "Replacement BIOS can remove software region checks; does not by itself change PAL/NTSC video timing. Use revision-appropriate installation.",
            "url": "https://consolemods.org/wiki/Saturn:Saturn_Mods_Wiki"
        },
        {
            "category": "Region and firmware",
            "title": "50/60 Hz and switchless region mods",
            "difficulty": "Soldering",
            "description": "Select regional video timing and region settings with a compatible board-specific modification. Check oscillator and colour encoding implications.",
            "url": "https://consolemods.org/wiki/Saturn:Saturn_Mods_Wiki"
        },
        {
            "category": "Region and firmware",
            "title": "Pseudo Saturn Kai",
            "difficulty": "Cartridge / software",
            "description": "Homebrew cartridge firmware with disc booting, save tools and selected ODE menus. Features depend on cartridge hardware.",
            "url": "https://ppcenter.webou.net/pskai/"
        },
        {
            "category": "Video",
            "title": "RGB SCART and external HDMI scaler",
            "difficulty": "Plug-in",
            "description": "Use a correctly wired Saturn RGB cable and a low-latency scaler for modern displays. Original CRT light guns generally require CRT timing.",
            "url": "https://consolemods.org/wiki/Saturn:Saturn_Mods_Wiki"
        }
    ]
}

PROFILES["atomiswave"] = {
    "uk": "2003 (arcade rollout; exact UK date not established)",
    "jp": "2003",
    "us": "2003 (arcade rollout)",
    "generation": "Dreamcast-era arcade hardware",
    "predecessor": "",
    "successor": "",
    "overview": "Sammy cartridge-based arcade platform derived from Sega Dreamcast technology. Interchangeable game cartridges and JAMMA cabinet integration made it a flexible alternative to dedicated arcade boards.",
    "media": "Solid-state ROM cartridges; MAME-style ZIP sets for Flycast emulation",
    "cpu": "Hitachi SH-4 32-bit RISC, 200 MHz",
    "gpu": "PowerVR2 graphics architecture",
    "memory": "16 MiB main RAM, 8 MiB video RAM, 2 MiB sound RAM (Dreamcast-class configuration)",
    "video": "15 kHz and 31 kHz arcade RGB output; display mode depends on cabinet and board settings",
    "audio": "Yamaha AICA sound processor, 64 sound channels",
    "ports": "JAMMA cabinet interface, cartridge connector, expansion interfaces for game-specific I/O",
    "storage": "ROM cartridges and board nonvolatile settings; AW-card/network features on selected games",
    "revisions": "Standard Atomiswave motherboard and interchangeable cartridge releases; distinguish original board/cartridge combinations from unofficial conversions.",
    "accessories": "JAMMA cabinets, joystick/button controls, lightgun and steering controls with appropriate game-specific I/O; AW-Net accessories for supported titles.",
    "guides": [
        "Keep MAME/Flycast ZIP short names unchanged",
        "Use the Atomiswave BIOS awbios.zip in the emulator's required BIOS location",
        "Check game-specific controls and video settings before testing on hardware",
        "ROM checksum match is not a guarantee of emulator compatibility"
    ],
    "sources": [
        [
            "MAME Atomiswave driver",
            "https://github.com/mamedev/mame/blob/master/src/mame/sega/dc_atomiswave.cpp"
        ],
        [
            "Flycast documentation",
            "https://docs.libretro.com/library/flycast/"
        ],
        [
            "Atomiswave hardware archive",
            "https://atomiswave.info/hardware/"
        ]
    ]
}

PROFILES["model2"] = {
    "uk": "1993–1994 arcade rollout",
    "jp": "1993",
    "us": "1993–1994 arcade rollout",
    "generation": "Second-generation Sega 3D arcade board",
    "predecessor": "",
    "successor": "model3",
    "overview": "Sega texture-mapped 3D arcade platform, developed with technology from Martin Marietta/Lockheed Martin. Games include Daytona USA, Sega Rally Championship, Virtua Cop and The House of the Dead.",
    "cpu": "Intel i960-KB, 25 MHz",
    "gpu": "Custom geometry and texture-mapping hardware; changes across board revisions",
    "memory": "Board and revision dependent; separate program, graphics and sound memory",
    "video": "Medium-resolution arcade RGB (24 kHz class); cabinet-specific timing",
    "audio": "Motorola 68000 sound CPU; Yamaha PCM/SCSP hardware varies with revision",
    "media": "Dedicated game ROM boards; emulator ZIP sets",
    "ports": "Cabinet-specific harnesses, I/O and link interfaces",
    "storage": "Game ROMs and nonvolatile operator settings",
    "revisions": "Model 2, 2A-CRX, 2B-CRX and 2C-CRX; geometry, sound and ROM-board compatibility differ.",
    "accessories": "Steering wheels, pedals, force-feedback drive boards, light guns, joysticks, link boards and cabinet-specific controls.",
    "guides": [
        "Preserve original ROM ZIP short names",
        "Use the DAT matching the installed Recalbox Model 2 emulator",
        "Keep parent and required I/O ROM sets available",
        "Test service menu, calibration and linked cabinets separately"
    ],
    "sources": [
        [
            "Recalbox Model 2",
            "https://wiki.recalbox.com/en/emulators/arcade/sega-model-2"
        ],
        [
            "MAME driver",
            "https://github.com/mamedev/mame/blob/master/src/mame/sega/model2.cpp"
        ]
    ]
}

PROFILES["model3"] = {
    "uk": "1996 arcade rollout",
    "jp": "1996",
    "us": "1996 arcade rollout",
    "generation": "Third-generation Sega 3D arcade board",
    "predecessor": "model2",
    "successor": "",
    "overview": "Sega high-end 3D arcade platform with Lockheed Martin Real3D graphics. Titles include Virtua Fighter 3, Scud Race, Daytona USA 2, The Lost World: Jurassic Park and Star Wars Trilogy Arcade.",
    "cpu": "PowerPC 603/603e/603ev, 66–166 MHz depending on step",
    "gpu": "Dual Lockheed Martin Real3D/PRO-1000 graphics processors",
    "memory": "Revision-specific program, texture and graphics memory",
    "video": "Medium-resolution arcade RGB, cabinet-specific timing",
    "audio": "Motorola 68000 sound CPU and two Yamaha SCSP sound processors; optional game-specific digital sound boards",
    "media": "Game ROM boards; Supermodel ZIP sets",
    "ports": "Cabinet I/O, controls, drive boards and game-specific network/link interfaces",
    "storage": "ROM boards and nonvolatile operator settings",
    "revisions": "Step 1.0, 1.5, 2.0 and 2.1; CPU clocks and board compatibility differ.",
    "accessories": "Steering and force-feedback hardware, pedals, light guns, analogue joysticks, link boards and cabinet-specific motion systems.",
    "guides": [
        "Preserve ROM ZIP short names",
        "Use Supermodel reference DAT appropriate to Recalbox version",
        "Keep required parent archives alongside clones",
        "Configure service/test controls and calibrate game-specific inputs"
    ],
    "sources": [
        [
            "Supermodel documentation",
            "https://docs.libretro.com/library/supermodel/"
        ],
        [
            "Recalbox ROM DATs",
            "https://wiki.recalbox.com/en/tutorials/arcade/romsets-and-dats"
        ],
        [
            "System 16 Step 2.0",
            "https://www.system16.com/hardware.php?gid=2088&id=719"
        ]
    ]
}


PROFILES["dreamcast"] = {
    "uk": "14 October 1999",
    "jp": "27 November 1998",
    "us": "9 September 1999",
    "predecessor": "saturn",
    "successor": None,
    "generation": "Sixth",
    "overview": "Sega's final home console introduced built-in modem connectivity, GD-ROM media, analogue controls and the Visual Memory Unit. Sega discontinued console production in 2001 and moved to third-party software publishing. RetroDB indexes GDI and CHD images and verifies RetroAchievements hashes independently of full disc preservation checks.",
    "cpu": "Hitachi SH-4 32-bit RISC, 200 MHz",
    "gpu": "NEC / VideoLogic PowerVR2 (CLX2), 100 MHz; tile-based deferred rendering",
    "memory": "16 MiB main RAM, 8 MiB video RAM, 2 MiB sound RAM",
    "media": "GD-ROM (approximately 1 GB), CD-ROM / MIL-CD on compatible revisions, audio CD",
    "video": "Composite, RGB SCART, S-Video and 31 kHz VGA (480p) with compatible cables and games; PAL/NTSC timing varies",
    "audio": "Yamaha AICA with ARM7 sound CPU, 64 sound channels, analogue stereo output",
    "ports": "Four controller ports, AV output, serial port, removable modem interface; 33.6 or 56 kbps modem depending on region",
    "storage": "VMU (128 KiB flash, 200 user save blocks), third-party memory cards; no stock internal hard drive",
    "revisions": "VA0, VA1 and VA2/VA2.1 motherboard families. Optical drive interfaces, voltage and MIL-CD support vary. Identify the actual board before installing an optical drive emulator.",
    "accessories": "Controller, Visual Memory Unit (VMU), vibration pack, keyboard, mouse, arcade stick, racing wheel, fishing controller, CRT light gun, VGA box, broadband adapter and microphone.",
    "guides": [
        "Check motherboard and drive interface compatibility before choosing GDEMU or another optical drive emulator",
        "Preserve original GDI track files and descriptor; use CHD as an optional compressed representation",
        "Check VGA, RGB and light gun compatibility for each release",
        "Verify the local RetroAchievements hash separately from full Redump or TOSEC track checksums",
        "Back up VMU saves and check community online service compatibility"
    ],
    "sources": [
        ["Sega hardware history", "https://www.sega.jp/history/hard/dreamcast/"],
        ["Dreamcast architecture", "https://www.copetti.org/writings/consoles/dreamcast/"],
        ["Dreamcast hardware reference", "https://retrotechwiki.com/Sega_Dreamcast"]
    ]
}


PROFILES["playstation-vita"] = {
    "uk": "22 February 2012", "jp": "17 December 2011", "us": "22 February 2012",
    "predecessor": "playstation-portable", "successor": None, "generation": "Eighth",
    "overview": "Sony's second dedicated handheld introduced dual analogue sticks, a touchscreen and rear touchpad. PlayStation TV uses related hardware for television play, with title-specific compatibility restrictions. RetroDB reads installed application metadata without modifying the original folders.",
    "cpu": "Quad-core ARM Cortex-A9",
    "gpu": "PowerVR SGX543MP4+",
    "memory": "512 MiB system RAM; 128 MiB video RAM",
    "media": "Proprietary Vita game cards and digital downloads",
    "video": "960 × 544 handheld display; OLED on PCH-1000, LCD on PCH-2000; HDMI on PlayStation TV",
    "audio": "Stereo speakers and headphone jack on handhelds; HDMI audio on PlayStation TV",
    "ports": "Wi-Fi, Bluetooth, touchscreen and rear touchpad on handhelds; selected PCH-1000 models include 3G; PlayStation TV has Ethernet, USB and HDMI",
    "storage": "Proprietary memory cards; 1 GB internal user storage on PCH-2000 and PlayStation TV; microSD via compatible homebrew adapters",
    "revisions": "PCH-1000 OLED, PCH-2000 LCD slim, VTE-1000 PlayStation TV (Vita TV in Japan). PlayStation TV compatibility is title-specific and may require additional controls or software.",
    "accessories": "Memory cards, game cards, charging cables, grips, SD2Vita adapters on modified systems, DualShock 3/4 for PlayStation TV.",
    "guides": ["Keep app, patch and addcont title ID folders intact", "Back up savedata separately", "Check PS TV controls and compatibility by title ID", "Use Vita3K compatibility reports separately from native hardware support"],
    "sources": [["PlayStation Vita user guide","https://manuals.playstation.net/document/en/psvita/"],["Vita3K compatibility","https://vita3k.org/compatibility.html"]]
}


# Hardware lineage is independent of whether a system has an indexed library.
# Add-ons are explicitly distinguished from standalone console generations.
HARDWARE_NAMES = {
    "sg1000": "Sega SG-1000",
    "master-system": "Sega Master System",
    "mega-drive": "Sega Mega Drive / Genesis",
    "megacd": "Sega Mega CD / Sega CD",
    "sega-32x": "Sega 32X",
    "gamecube": "Nintendo GameCube",
    "nintendo-64": "Nintendo 64",
    "wii-u": "Nintendo Wii U",
    "playstation-4": "Sony PlayStation 4",
    "xbox-360": "Microsoft Xbox 360",
    "model1": "Sega Model 1",
    "naomi": "Sega NAOMI",
}

PROFILES.setdefault("sg1000", {}).update(
    predecessor=None, successor="master-system",
)
PROFILES.setdefault("megacd", {}).update(
    predecessor=None, successor=None, host="mega-drive",
    lineage_note="CD-ROM expansion for the Mega Drive, not a standalone console generation. The Saturn was Sega's next standalone home console.",
)
PROFILES.setdefault("gamecube", {}).update(
    predecessor="nintendo-64", successor="wii",
)
PROFILES["wii"].update(predecessor="gamecube", successor="wii-u")
PROFILES["playstation-3"]["successor"] = "playstation-4"
PROFILES["playstation-portable"]["successor"] = "playstation-vita"
PROFILES["saturn"]["predecessor"] = "mega-drive"
PROFILES["sega-32x"].update(
    predecessor=None, successor=None, host="mega-drive",
    lineage_note="32-bit cartridge expansion for the Mega Drive; compatible with selected Mega CD combinations. Saturn is a separate console generation.",
)
PROFILES["model2"]["predecessor"] = "model1"
PROFILES["model3"]["successor"] = "naomi"
PROFILES["atomiswave"].update(
    predecessor=None, successor=None,
    lineage_note="Sammy arcade platform based on Dreamcast technology; not a direct successor in Sega's home-console or Model arcade-board lineage.",
)
PROFILES["dreamcast"]["lineage_note"] = "Sega's final home console."
PROFILES["playstation-vita"]["lineage_note"] = "Sony's final dedicated PlayStation handheld; PlayStation TV is a hardware variant, not a successor."

PROFILES["gamegear"] = {
    "uk": "1991", "jp": "6 October 1990", "us": "1991",
    "generation": "Fourth", "predecessor": None, "successor": None,
    "overview": "Sega's colour handheld, based on Master System architecture. RetroDB recursively indexes raw .gg ROMs and checks official RetroAchievements hashes.",
    "cpu": "Zilog Z80-compatible processor (~3.58 MHz)",
    "memory": "8 KiB RAM; 16 KiB VRAM", "media": "Game Gear cartridges",
    "video": "160 × 144 colour LCD", "audio": "PSG; stereo headphone output",
    "guides": ["Keep alphabetical folders intact", "Verify ROM MD5 against No-Intro and RetroAchievements"]
}
HARDWARE_NAMES["gamegear"] = "Sega Game Gear"

PROFILES["master-system"] = {
    "uk": "1987", "jp": "20 October 1985 (Mark III); Master System 1987", "us": "1986",
    "generation": "Third", "predecessor": "sg1000", "successor": "mega-drive",
    "overview": "Sega's 8-bit home console, derived from the Japanese Mark III. RetroDB recursively indexes raw .sms ROMs and verifies registered RetroAchievements hashes.",
    "cpu": "Zilog Z80-compatible processor (~3.58 MHz)",
    "memory": "8 KiB RAM; 16 KiB VRAM",
    "media": "Cartridges and Sega Cards (supported models)",
    "video": "Typically 256 × 192 pixels",
    "audio": "SN76489-compatible PSG; optional FM audio on supported Japanese hardware",
    "revisions": "Mark III, Master System, Master System II",
    "guides": ["Keep alphabetical folders intact", "Verify exact ROM MD5 against No-Intro and RetroAchievements"]
}

HARDWARE_NAMES["gameboy"] = "Nintendo Game Boy"
HARDWARE_NAMES["gameboycolor"] = "Nintendo Game Boy Color"
PROFILES["gameboy"] = {
    "uk": "1990", "jp": "21 April 1989", "us": "1989",
    "generation": "Fourth", "predecessor": None, "successor": "gameboycolor",
    "overview": "Nintendo's original monochrome handheld. RetroDB indexes raw .gb ROMs and verifies registered RetroAchievements hashes.",
    "cpu": "Sharp SM83-compatible 8-bit processor, 4.19 MHz",
    "memory": "8 KiB work RAM; 8 KiB video RAM",
    "media": "Game Boy cartridges",
    "video": "160 × 144 monochrome LCD, four shades",
    "audio": "Four sound channels; stereo headphone output",
    "revisions": "DMG-01, Game Boy Pocket, Game Boy Light",
    "guides": ["Keep alphabetical folders intact", "Verify ROM MD5 against No-Intro and RetroAchievements"]
}

HARDWARE_NAMES["gameboyadvance"] = "Nintendo Game Boy Advance"
PROFILES["gameboycolor"] = {
    "uk": "1998", "jp": "21 October 1998", "us": "1998",
    "generation": "Fifth", "predecessor": "gameboy", "successor": "gameboyadvance",
    "overview": "Nintendo colour handheld with backward compatibility for Game Boy cartridges.",
    "cpu": "Sharp SM83-compatible 8-bit processor, up to 8.39 MHz",
    "memory": "32 KiB work RAM; 16 KiB video RAM", "media": "Game Boy and Game Boy Color cartridges",
    "video": "160 × 144 colour LCD", "audio": "Four sound channels", "revisions": "CGB-001",
    "guides": ["Verify raw .gbc ROM MD5 against No-Intro and RetroAchievements"]
}
PROFILES["gameboyadvance"] = {
    "uk": "2001", "jp": "21 March 2001", "us": "2001",
    "generation": "Sixth", "predecessor": "gameboycolor", "successor": "nintendo-ds",
    "overview": "Nintendo's 32-bit handheld, with backward compatibility on original and SP models.",
    "cpu": "ARM7TDMI, 16.78 MHz", "memory": "256 KiB external and 32 KiB internal work RAM; 96 KiB VRAM",
    "media": "Game Boy Advance cartridges", "video": "240 × 160 colour LCD", "audio": "Stereo PCM and legacy sound channels",
    "revisions": "AGB-001, Game Boy Advance SP, Game Boy Micro",
    "guides": ["Verify raw .gba ROM MD5 against No-Intro and RetroAchievements"]
}
HARDWARE_NAMES.setdefault("nintendo-ds", "Nintendo DS")
