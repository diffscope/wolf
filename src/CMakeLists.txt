include("conf.cmake")

wolf_init_buildsystem()

find_package(Threads REQUIRED)

# The plugin layout is the default of the repo helper, lib/<install name>/plugins, which is
# lib/synthrt-wolf/plugins here. synthrt and dsinfer use the same default, so every library built
# on synthrt keeps its plugins beside its own library directory rather than in a shared
# lib/plugins root.

add_subdirectory(util)

add_subdirectory(lib)

add_subdirectory(plugins)

if(WOLF_BUILD_TESTS)
    add_subdirectory(tests)
endif()

wolf_install()

wolf_finish_buildsystem()

if(WOLF_INSTALL)
    # Install copyright
    install(FILES ../LICENSE
        DESTINATION ${CMAKE_INSTALL_DATADIR}/${WOLF_INSTALL_NAME}
    )
endif()
