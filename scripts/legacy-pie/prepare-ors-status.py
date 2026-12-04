from pathlib import Path
import hashlib,json,sys
root=Path(sys.argv[1])
marker=root/'bootable/recovery/.op6xt-legacy-pie-stage.json'
state=json.loads(marker.read_text())
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
for rel,d in state.items():
    assert sha((root/rel).read_text())==d,rel
updates={}
def replace(rel,old,new,count=1):
    s=updates.get(rel,(root/rel).read_text())
    assert s.count(old)==count,(rel,old,s.count(old))
    updates[rel]=s.replace(old,new)
r='bootable/recovery/'
h=r+'openrecoveryscript.hpp'
c=r+'openrecoveryscript.cpp'
g=r+'gui/gui.cpp'
a=r+'gui/action.cpp'
oh=r+'orscmd/orscmd.h'
oc=r+'orscmd/orscmd.cpp'
replace(h,'typedef void (*VoidFunction)();','typedef void (*StatusFunction)(int);')
replace(h,'static VoidFunction call_after_cli_command;','static StatusFunction call_after_cli_command;')
replace(h,'static int run_script_file();','static int run_script_file(int* execution_status = nullptr);')
replace(h,'Call_After_CLI_Command(VoidFunction fn)','Call_After_CLI_Command(StatusFunction fn)')
replace(h,'static void Run_CLI_Command(const char* command);','static int Run_CLI_Command(const char* command);')
replace(c,'OpenRecoveryScript::VoidFunction OpenRecoveryScript::call_after_cli_command;','OpenRecoveryScript::StatusFunction OpenRecoveryScript::call_after_cli_command;')
replace(c,'int OpenRecoveryScript::run_script_file(void) {','int OpenRecoveryScript::run_script_file(int* execution_status) {\n    // ORS navigation/reboot result is distinct from actual command execution.\n    if (execution_status) *execution_status = 1;')
replace(c,'\n\t\ttmp_tmp = ret_val;','\n\t\ttmp_tmp = ret_val;\n        if (execution_status) *execution_status = ret_val != 0;')
replace(c,'void OpenRecoveryScript::Run_CLI_Command(const char* command) {\n\tstring tmp = command;','int OpenRecoveryScript::Run_CLI_Command(const char* command) {\n    int status = 0;\n\tstring tmp = command;')
replace(c,'\tstring cmd_str = parts[0];','\tif (parts.empty()) {\n        call_after_cli_command(1);\n        return 1;\n    }\n\tstring cmd_str = parts[0];')
replace(c,r'''			if (OpenRecoveryScript::copy_script_file(filename) == 0) {
				LOGINFO("Unable to copy script file\n");
			} else {
				OpenRecoveryScript::run_script_file();
			}
		} else {
			LOGINFO("Missing parameter: script file name\n");
		}''',r'''			if (OpenRecoveryScript::copy_script_file(filename) == 0) {
				LOGINFO("Unable to copy script file\n");
                status = 1;
			} else {
				OpenRecoveryScript::run_script_file(&status);
			}
		} else {
			LOGINFO("Missing parameter: script file name\n");
            status = 1;
		}''')
replace(c,r'''			LOGINFO("Missing parameter: var name\n");''',r'''			LOGINFO("Missing parameter: var name\n");
            status = 1;''')
replace(c,r'''		if (parts.size() == 1) {
			gui_err("no_pwd=No password provided.");''',r'''		if (parts.size() == 1) {
			gui_err("no_pwd=No password provided.");
            status = 1;''')
replace(c,r'''			if (PartitionManager.Decrypt_Device(pass, atoi(userid.c_str())) == 0) {''',r'''			if (PartitionManager.Decrypt_Device(pass, atoi(userid.c_str())) == 0) {''') # deliberately unchanged
replace(c,r'''					Run_OpenRecoveryScript_Action();
				}
			}
		}
	} else if (cmd_str == "console_message"''',r'''					Run_OpenRecoveryScript_Action();
				}
			} else {
                status = 1;
            }
		}
	} else if (cmd_str == "console_message"''')
replace(c,r'''	} else if (OpenRecoveryScript::Insert_ORS_Command(command)) {
		OpenRecoveryScript::run_script_file();
	}

	// let the GUI close the output fd and restart the command listener
	call_after_cli_command();
	LOGINFO("Done reading ORS command from command line\n");
}''',r'''	} else if (OpenRecoveryScript::Insert_ORS_Command(command)) {
		OpenRecoveryScript::run_script_file(&status);
	} else {
        status = 1;
    }

	// The FIFO receives the real execution status, not the ORS navigation result.
	call_after_cli_command(status);
	LOGINFO("Done reading ORS command from command line\n");
    return status;
}''')
replace(a,r'''  operation_start("TWRP CLI Command");
  if (simulate)
    simulate_progress_bar();
  else
    OpenRecoveryScript::Run_CLI_Command(arg.c_str());
  operation_end(0);''',r'''  operation_start("TWRP CLI Command");
  int status = 0;
  if (simulate)
    simulate_progress_bar();
  else
    status = OpenRecoveryScript::Run_CLI_Command(arg.c_str());
  operation_end(status);''')
replace(oh,'#define ORS_OUTPUT_FILE "/system/bin/orsout"','#define ORS_OUTPUT_FILE "/system/bin/orsout"\n#define ORS_STATUS_PREFIX "[ORSCMD_STATUS="')
replace(g,r'''static void ors_command_done()
{
	gui_set_FILE(NULL);
	fclose(orsout);''',r'''static void ors_command_done(int status = 0)
{
	gui_set_FILE(NULL);
    // Send a terminal protocol record only to the client, not the GUI log.
    fprintf(orsout, "\n" ORS_STATUS_PREFIX "%d]\n", status ? 1 : 0);
	fclose(orsout);''')
replace(g,r'''			LOGINFO("Command cannot be performed, operation in progress.\n");
			fclose(orsout);''',r'''			LOGINFO("Command cannot be performed, operation in progress.\n");
			ors_command_done(1);''')
replace(oc,'char command[1024], result[512];','char command[1024] = {};')
replace(oc,r'''	memset(&result, 0, sizeof(result));
	while (read(read_fd, &result, sizeof(result)) > 0) {
		result[510] = '\n';
		result[511] = '\0';
		printf("%s", result);
		memset(&result, 0, sizeof(result));
	}
	close(write_fd);
	close(read_fd);
	return 0;''',r'''	FILE* output = fdopen(read_fd, "r");
    if (!output) {
        close(read_fd);
        close(write_fd);
        return 1;
    }
    char* line = nullptr;
    size_t capacity = 0;
    int status = 1;
    bool got_status = false;
    while (getline(&line, &capacity, output) >= 0) {
        if (strcmp(line, ORS_STATUS_PREFIX "0]\n") == 0 ||
            strcmp(line, ORS_STATUS_PREFIX "1]\n") == 0) {
            got_status = true;
            status = line[strlen(ORS_STATUS_PREFIX)] == '0' ? 0 : 1;
        } else {
            fputs(line, stdout);
            fflush(stdout);
        }
    }
    bool io_error = ferror(output);
    free(line);
    fclose(output);
	close(write_fd);
    // Reboot may terminate recovery before a terminal record is possible.
    if (!got_status && strcmp(argv[1], "reboot") == 0 && !io_error)
        return 0;
    if (!got_status || io_error) {
        fprintf(stderr, "OrangeFox did not return a command status.\n");
        return 1;
    }
	return status;''')
for rel,s in updates.items():
    (root/rel).write_text(s)
    state[rel]=sha(s)
marker.write_text(json.dumps(state,indent=2)+'\n')
print('ORS execution status and FIFO client protocol patched')
